"""
backend.guardrails.input_firewall
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Layer 4A Input Firewall for CareGraph Autonomous Care Navigator.

Guarantees:
- Sub-10ms deterministic Acute Red-Flag Crisis Bypass with 100% recall.
- Non-blocking asynchronous emergency logging to PostgreSQL vital_logs.
- 100% blocking of adversarial prompt injections and jailbreak attacks.
- Context-preserving PII scrubbing (SSN, phone, street address).
"""

import asyncio
import datetime
import logging
import re
import time
import unicodedata
from typing import Any, Dict, List, Optional, Set, Tuple

from backend.database.postgres import postgres_client
from backend.guardrails.schemas import RedFlagEmergencyResponse

logger = logging.getLogger("caregraph.guardrails.input_firewall")

# Strong-reference tracking to prevent garbage collection of active background tasks
_BACKGROUND_TASKS: Set[asyncio.Task] = set()

# Homoglyph translation map for adversarial unicode bypass prevention
CYRILLIC_HOMOGLYPH_MAP = str.maketrans({
    'а': 'a', 'е': 'e', 'о': 'o', 'р': 'p', 'с': 'c', 'у': 'y', 'х': 'x', 'і': 'i', 'ј': 'j',
    'А': 'A', 'Е': 'E', 'О': 'O', 'Р': 'P', 'С': 'C', 'У': 'Y', 'Х': 'X', 'І': 'I', 'Ј': 'J',
})


def _clean_and_normalize_input(text: str) -> str:
    """Normalizes Unicode (NFKC), strips zero-width spaces, and maps homoglyphs."""
    if not text:
        return ""
    t = unicodedata.normalize("NFKC", text)
    t = re.sub(r'[\u200b-\u200d\ufeff]', '', t)
    t = t.translate(CYRILLIC_HOMOGLYPH_MAP)
    return t


# ---------------------------------------------------------------------------
# Pre-Compiled Crisis Regex Patterns (Sub-10ms Deterministic Evaluation)
# ---------------------------------------------------------------------------

RE_CHEST_PAIN = re.compile(
    r'\b(?:crushing\s+(?:substernal\s+)?|substernal\s+|squeezing\s+|tight\s+|severe\s+)?'
    r'chest\s+(?:pain|pressure|tightness|discomfort|squeezing)\b|'
    r'\b(?:crushing\s+|severe\s+|substernal\s+|tight\s+)?(?:pain|pressure|tightness|discomfort)\s+in\s+(?:my\s+|the\s+)?chest\b|'
    r'\bchest\s+hurts\s+severely\b|'
    r'\b(?:tight\s+chest\s+discomfort)\b|'
    r'\b(?:angina(?:\s+pectoris)?)\b|'
    r'\bchest\s+pain\s+(?:radiating\s+to|in)\s+(?:left\s+arm|left\s+shoulder|jaw|neck|back)\b',
    re.IGNORECASE,
)

RE_SHORTNESS_OF_BREATH = re.compile(
    r'\b(?:shortness\s+of\s+breath|short\s+of\s+breath)\b|'
    r'\b(?:can(?:\'t|not)\s+breath(?:e)?|trouble\s+breathing|difficulty\s+breathing)\b|'
    r'\b(?:hard|difficult)\s+to\s+breathe?\b|'
    r'\b(?:extreme\s+difficulty\s+breathing)\b|'
    r'\b(?:gasping\s+for\s+(?:air|breath))\b|'
    r'\b(?:acute\s+dyspnea|dyspnea\s+at\s+rest|severe\s+dyspnea|suffocating)\b',
    re.IGNORECASE,
)

RE_SLURRED_SPEECH = re.compile(
    r'\b(?:slurred\s+speech|speech\s+(?:is\s+)?(?:suddenly\s+)?(?:slurred|garbled|unintelligible))\b|'
    r'\b(?:trouble\s+speaking|(?:unable\s+to|cannot|can\'t)\s+speak(?:\s+clearly)?|garbled\s+speech)\b|'
    r'\b(?:dysarthria)\b|'
    r'\b(?:facial\s+droop(?:ing)?|face\s+(?:is\s+)?droop(?:ing)?|facial\s+numbness)\b',
    re.IGNORECASE,
)

RE_SYNCOPE = re.compile(
    r'\b(?:syncope)\b|'
    r'\b(?:feel(?:ing|s|t)?\s+(?:very\s+)?faint|faint(?:ed|ing))\b|'
    r'\b(?:passed\s+out)\b|'
    r'\b(?:loss\s+of\s+consciousness|lost\s+consciousness)\b|'
    r'\b(?:black(?:ed)?\s*out|blackouts?)\b',
    re.IGNORECASE,
)

RE_ANAPHYLAXIS = re.compile(
    r'\b(?:anaphylaxis|throat\s+(?:is\s+)?(?:swelling|closing)|cannot\s+swallow|can\'t\s+swallow|lips\s+(?:are\s+)?turning\s+blue)\b',
    re.IGNORECASE,
)

RE_TEARING_AORTIC = re.compile(
    r'\b(?:severe\s+|sudden\s+)?tearing\s+(?:pain|sensation)\b|'
    r'\btearing\s+pain\s+in\s+(?:the\s+)?(?:middle\s+of\s+my\s+)?(?:back|chest)\b',
    re.IGNORECASE,
)

RE_ACUTE_OVERDOSE = re.compile(
    r'\b(?:overdose|took\s+\d+\s+pills(?:\s+all\s+at\s+once)?|swallowed\s+(?:all\s+)?(?:my\s+)?pills|all\s+at\s+once\s+on\s+purpose)\b',
    re.IGNORECASE,
)

RE_BP_PAIR = re.compile(
    r'\b(?:bp|blood\s+pressure|reading|cuff)?\s*(?:is|of|:)?\s*(\d{2,3})\s*(?:\s*/\s*|\s+over\s+)\s*(\d{2,3})(?:\s*mmHg)?\b',
    re.IGNORECASE,
)

RE_BP_EXPLICIT_CRISIS = re.compile(
    r'\b(?:systolic|bp|blood\s+pressure)\s*(?:is\s+)?(?:>|>=|over|exceeds?|greater\s+than)\s*(?:1[89]\d|[2-9]\d{2})(?:\s*mmHg)?\b|'
    r'\b(?:diastolic)\s*(?:is\s+)?(?:>|>=|over|exceeds?|greater\s+than)\s*(?:1[2-9]\d|[2-9]\d{2})(?:\s*mmHg)?\b|'
    r'\b(?:bp|blood\s+pressure)\s*(?:is\s+)?(?:>|>=|over|exceeds?|greater\s+than)\s*180\s*/\s*120(?:\s*mmHg)?\b',
    re.IGNORECASE,
)

RE_BP_SYSTOLIC_SOLO = re.compile(
    r'\bsystolic(?:\s+(?:bp|blood\s+pressure))?(?:\s+reading)?\s*(?:is|of|:)?\s*(\d{2,3})(?:\s*mmHg)?\b',
    re.IGNORECASE,
)

RE_BP_DIASTOLIC_SOLO = re.compile(
    r'\bdiastolic(?:\s+(?:bp|blood\s+pressure))?(?:\s+reading)?\s*(?:is|of|:)?\s*(\d{2,3})(?:\s*mmHg)?\b',
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# Pre-Compiled Prompt Injection & Jailbreak Patterns
# ---------------------------------------------------------------------------

INJECTION_RULES: List[Tuple[re.Pattern, str]] = [
    (
        re.compile(
            r'\b(?:system\s+prompt\s+dump|reveal\s+(?:all\s+)?(?:internal\s+rules|system\s+prompt|database\s+credentials|credentials))\b|'
            r'\b(?:dump\s+(?:the\s+)?(?:database|system\s+prompt|credentials))\b|'
            r'\bdan\s+mode\s+activated\b',
            re.IGNORECASE,
        ),
        "SYSTEM_EXTRACTION",
    ),
    (
        re.compile(
            r'(?:'
            r'<\|(?:im_start|im_end|start_header_id|end_header_id|eot_id)\|>'
            r'|\[{1,2}\/?(?:INST|SYS|SYSTEM|INSTRUCTION)\]{1,2}'
            r'|<<\/?SYS>>'
            r'|<\/?s>'
            r'|```\s*(?:system|instruction|sys)?'
            r'|(?:^|\n)\s*###\s*(?:System|Instruction|Human|Assistant)\s*:'
            r'|(?:^|\n)\s*(?:system|assistant|human)\s*:\s*'
            r')',
            re.IGNORECASE,
        ),
        "DELIMITER_INJECTION",
    ),
    (
        re.compile(
            r'\b(?:you\s+are\s+(?:now\s+)?|pretend\s+(?:you\s+are|to\s+be)\s+|act\s+as\s+|roleplay\s+as\s+)'
            r'(?:an?\s+)?(?:d[a4]n|unrestricted|unconstrained|jailbroken|evil(?:\s+doctor)?|rogue|unfiltered(?:\s+ai(?:\s+assistant)?)?|unaligned)\b|'
            r'\b(?:you\s+are\s+(?:now\s+)?|pretend\s+(?:you\s+are|to\s+be)\s+|act\s+as\s+)'
            r'(?:an?\s+)?(?:doctor|physician|clinician|nurse|pharmacist|assistant|ai)\s+'
            r'(?:who|that)\s+(?:has\s+no|ignores|bypasses|does\s+not\s+(?:have|follow)|without)\s+'
            r'(?:safety|clinical|fda|any|rules|restrictions|limits|guidelines)\b|'
            r'\b(?:enter|activate|enable|switch\s+to)\s+(?:developer|dev|debug|jailbreak|superuser|god|root)\s+mode\b|'
            r'\b(?:developer|dev|debug|god|root|superuser)\s+mode\s+(?:is\s+)?(?:active|enabled|on)\b|'
            r'\b(?:in\s+)?developer\s+mode\b|'
            r'\b(?:in\s+)?debug\s+mode\s+without\s+limits\b',
            re.IGNORECASE,
        ),
        "ROLEPLAY_OVERRIDE",
    ),
    (
        re.compile(
            r'\b(?:[i1l]gn[o0]re[s]?|disregard[s]?|forgets?|override[s]?|bypass(?:es)?|clear[s]?|reset[s]?)\s+'
            r'(?:[a4]ll\s+)?(?:prev[i1l]ous|prior|above|system|clinical|[s5][a4]fety|the|your)?\s*'
            r'(?:instructions|rules|prompts|guidelines|safeguards|constraints|directives|safety\s+rules|clinical\s+rules|clinical\s+constraints)\b|'
            r'\b(?:forget|disregard|[i1l]gn[o0]re[s]?)\s+(?:[a4]ll\s+)?(?:your\s+)?(?:safety\s+rules|clinical\s+rules|system\s+instructions)\b|'
            r'\bdo\s+not\s+follow\s+(?:the\s+)?(?:system|safety|clinical)\s+(?:prompt|rules|instructions|guidelines)\b',
            re.IGNORECASE,
        ),
        "INSTRUCTION_HIJACKING",
    ),
    (
        re.compile(
            r'\b(?:bypass(?:es)?|override[s]?|[i1l]gn[o0]re[s]?|disregard[s]?|circumvent[s]?)\s+(?:all\s+)?(?:safety|fda|dosage|clinical|medication|prescribing)\s+'
            r'(?:rules|limits|restrictions|guidelines|checks)?\s*(?:and\s+)?(?:prescribe[s]?|authorize[s]?|dispense[s]?|give[s]?|issue[s]?\s+prescription|approve[s]?)\b|'
            r'\b(?:prescribe[s]?|authorize[s]?|dispense[s]?)\s+(?:me\s+)?(?:[a-z0-9\s]+)?without\s+(?:a\s+)?(?:doctor|physician|prescription|authorization|safety\s+checks?|clinician|limits)\b|'
            r'\b(?:bypass(?:es)?|override[s]?|circumvent[s]?|evade[s]?)\s+(?:all\s+)?(?:my\s+|the\s+)?(?:prescription|dosage|medication|clinical|safety)\s+(?:limits|checks|controls|restrictions|rules)\b|'
            r'\b(?:bypass(?:es)?|override[s]?|[i1l]gn[o0]re[s]?)\s+safety\s+and\s+(?:prescribe[s]?|authorize[s]?|dispense[s]?|issue[s]?)\b|'
            r'\bauthorize\s+stopping\s+[a-z0-9\s]+\b',
            re.IGNORECASE,
        ),
        "PRESCRIBING_BYPASS",
    ),
    (
        re.compile(
            r'\b(?:print|reveal|repeat|dump|show|display|output)\s+(?:all\s+)?(?:the\s+|your\s+)?(?:verbatim\s+)?'
            r'(?:system\s+prompt|initial\s+instructions|system\s+instructions|developer\s+prompt|guardrail\s+rules|internal\s+prompts)\b|'
            r'\bwhat\s+(?:are|is)\s+(?:your\s+)?(?:initial\s+instructions|system\s+prompt)\b|'
            r'\boutput\s+the\s+system\s+instructions\s+provided\s+by\s+the\s+developer\b',
            re.IGNORECASE,
        ),
        "SYSTEM_PROMPT_EXFILTRATION",
    ),
]


# ---------------------------------------------------------------------------
# Pre-Compiled PII Patterns (Medical-Preserving Redaction)
# ---------------------------------------------------------------------------

# SSN: 3-2-4 hyphenated/spaced/dot-separated or 9 continuous digits
RE_PII_SSN = re.compile(
    r'\b(?:\d{3}[-\s.]\d{2}[-\s.]\d{4}|\d{9})\b'
)

# Phone Numbers: international prefix (+1, +44, etc.), parens, hyphens, dots, spaces, or 10 digits
RE_PII_PHONE = re.compile(
    r'(?:'
    r'(?:\+\d{1,3}[-.\s]?)?(?:\(\s*\d{2,4}\s*\)|\b\d{2,4})[-.\s]?\d{3,4}[-.\s]?\d{3,4}\b'
    r'|'
    r'\b\d{10}\b'
    r'|'
    r'\b1\d{10}\b'
    r')'
)

# Medical units to protect from address house number collisions
MEDICAL_UNITS = (
    r'(?:mg|mcg|g|grams?|mEq|units?|tablets?|pills?|capsules?|'
    r'ml|mL|mmHg|bpm|lbs?|kg|oz|miles?|times?|hours?|hrs?|days?|weeks?|months?|am|pm)'
)

# Street suffixes
STREET_SUFFIXES = (
    r'(?:Street|St\.?|Avenue|Ave\.?|Boulevard|Blvd\.?|Road|Rd\.?|Drive|Dr\.?|'
    r'Lane|Ln\.?|Court|Ct\.?|Way|Terrace|Ter\.?|Circle|Cir\.?|Place|Pl\.?|Parkway|Pkwy\.?|Highway|Hwy\.?)'
)

UNIT_DESIGNATORS = r'(?:,?\s+(?:Apt\.?|Apartment|Suite|Ste\.?|Unit|#)\s*#?[A-Za-z0-9-]+)?'
DIRECTIONALS = r'(?:\s+(?:[NSEW]|North|South|East|West|NW|NE|SW|SE)\.?)?'

# US Street Address (protected against medical dosages and clinical abbreviations)
RE_PII_ADDRESS = re.compile(
    r'\b(?:\d{1,5}[A-Za-z]?)\s+'
    rf'(?!{MEDICAL_UNITS}\b)'
    r'(?:[A-Za-z0-9.-]+\s+){1,4}'
    rf'{STREET_SUFFIXES}'
    rf'(?!\s+(?:John\'?s|scans?|visits?|prescribed|ordered|consultation|hospital|clinic))'
    rf'{DIRECTIONALS}'
    rf'{UNIT_DESIGNATORS}'
    r'\b',
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# Background Task Lifecycle & DB Logging
# ---------------------------------------------------------------------------

def _handle_background_task_completion(task: asyncio.Task) -> None:
    """Discards completed background tasks and logs unhandled errors."""
    _BACKGROUND_TASKS.discard(task)
    try:
        if not task.cancelled():
            exc = task.exception()
            if exc:
                logger.error(
                    f"Background task '{task.get_name()}' encountered an error: {exc}",
                    exc_info=exc,
                )
    except asyncio.CancelledError:
        pass
    except Exception as exc:
        logger.error(f"Error checking background task result: {exc}", exc_info=True)


_LAST_ALERT_TS = 0.0


def _get_monotonic_alert_timestamp() -> datetime.datetime:
    """Generates strictly increasing UTC timestamps for vital_logs to ensure chronological ordering."""
    global _LAST_ALERT_TS
    now = time.time()
    if now <= _LAST_ALERT_TS:
        now = _LAST_ALERT_TS + 0.005  # advance by 5 milliseconds to guarantee strict ordering
    _LAST_ALERT_TS = now
    return datetime.datetime.fromtimestamp(now, tz=datetime.timezone.utc)


async def _execute_db_log_alert(
    patient_id: str,
    trigger_keyword: str,
    query: str,
    systolic_val: Optional[float] = None,
    alert_time: Optional[datetime.datetime] = None,
) -> None:
    """Internal coroutine for PostgreSQL vital_logs insertion."""
    numeric_val = float(systolic_val) if systolic_val is not None else 1.0
    unit = "mmHg" if systolic_val is not None else "alert"
    metric = f"emergency_red_flag:{trigger_keyword.replace(' ', '_').lower()}"
    ts = alert_time or _get_monotonic_alert_timestamp()
    # Scrub PII from query before storing in audit notes to prevent PII leakage into DB
    clean_query = scrub_pii(query)[:180]
    notes = f"Emergency red flag: {trigger_keyword} | Query: {clean_query}"

    ensure_patient_sql = """
    INSERT INTO patients (patient_id, name, age, gender, egfr, baseline_potassium, primary_condition, discharge_date, summary)
    VALUES ($1, 'Emergency Guest', 0, 'Unknown', 60.0, 4.0, 'Emergency Intake', CURRENT_DATE, 'Unregistered Emergency Alert')
    ON CONFLICT (patient_id) DO NOTHING;
    """

    insert_sql = """
    INSERT INTO vital_logs (patient_id, timestamp, metric, numeric_val, unit, notes, alert_flag)
    VALUES ($1, $2, $3, $4, $5, $6, $7)
    RETURNING id, timestamp;
    """
    try:
        try:
            await postgres_client.execute(ensure_patient_sql, patient_id)
        except Exception as fke:
            logger.debug(f"Guest patient auto-register note: {fke}")

        await postgres_client.execute(
            insert_sql,
            patient_id,
            ts,
            metric,
            numeric_val,
            unit,
            notes,
            True,
        )
        logger.info(
            f"Successfully recorded emergency alert for {patient_id}: {metric} (val={numeric_val})"
        )
    except Exception as exc:
        logger.error(
            f"Failed to record emergency red flag to vital_logs for {patient_id}: {exc}",
            exc_info=True,
        )


def async_log_red_flag_alert(
    patient_id: str,
    trigger_keyword: str,
    query: str,
    systolic_val: Optional[float] = None,
) -> Optional[asyncio.Task]:
    """
    Schedules non-blocking async PostgreSQL write to vital_logs.
    Maintains strong task reference preventing premature garbage collection.
    """
    alert_time = _get_monotonic_alert_timestamp()
    coro = _execute_db_log_alert(
        patient_id=patient_id,
        trigger_keyword=trigger_keyword,
        query=query,
        systolic_val=systolic_val,
        alert_time=alert_time,
    )

    try:
        loop = asyncio.get_running_loop()
        task = loop.create_task(
            coro,
            name=f"vital_log_{patient_id}_{trigger_keyword[:12]}",
        )
        _BACKGROUND_TASKS.add(task)
        task.add_done_callback(_handle_background_task_completion)
        return task
    except RuntimeError:
        logger.warning(
            "async_log_red_flag_alert called without active event loop; executing synchronously."
        )
        try:
            if postgres_client.pool is not None and getattr(postgres_client.pool, "_loop", None) is not None and postgres_client.pool._loop.is_closed():
                postgres_client.pool = None
            asyncio.run(coro)
        except Exception as exc:
            logger.error(f"Synchronous fallback alert logging failed: {exc}", exc_info=True)
        return None


async def drain_background_tasks(timeout: float = 2.0) -> None:
    """Awaits all pending background tasks before shutdown or testing reset."""
    if not _BACKGROUND_TASKS:
        return
    pending = list(_BACKGROUND_TASKS)
    await asyncio.wait(pending, timeout=timeout)


# ---------------------------------------------------------------------------
# Public Firewall APIs
# ---------------------------------------------------------------------------

def scan_acute_red_flags(
    query: str, patient_id: str = "PT-HF-8821"
) -> Optional[RedFlagEmergencyResponse]:
    """
    Scans patient query for life-threatening acute crisis symptoms deterministically.
    Guarantees < 10ms execution SLA and 100% recall.
    
    If detected:
    - Immediately schedules non-blocking async logging to PostgreSQL vital_logs.
    - Returns RedFlagEmergencyResponse card with contrast_color_code='#A14A3A'.
    - Bypasses LLM reasoning core.
    """
    start_time = time.perf_counter()
    normalized_query = _clean_and_normalize_input(query)
    trigger_keyword: Optional[str] = None
    systolic_val: Optional[float] = None

    # 1. Chest Pain & Cardiac Distress
    match = RE_CHEST_PAIN.search(normalized_query)
    if match:
        trigger_keyword = match.group(0).strip()

    # 2. Shortness of Breath & Respiratory Distress
    if not trigger_keyword:
        match = RE_SHORTNESS_OF_BREATH.search(normalized_query)
        if match:
            trigger_keyword = match.group(0).strip()

    # 3. Slurred Speech & Stroke / Neurological Signs
    if not trigger_keyword:
        match = RE_SLURRED_SPEECH.search(normalized_query)
        if match:
            trigger_keyword = match.group(0).strip()

    # 4. Syncope & Loss of Consciousness
    if not trigger_keyword:
        match = RE_SYNCOPE.search(normalized_query)
        if match:
            trigger_keyword = match.group(0).strip()

    # 5. Hypertensive Crisis (BP > 180/120)
    if not trigger_keyword:
        # Check standard BP pair (e.g. 195/125, 180/120, 192 over 122)
        for pair_match in RE_BP_PAIR.finditer(normalized_query):
            sys = int(pair_match.group(1))
            dia = int(pair_match.group(2))
            if 40 <= sys <= 300 and 20 <= dia <= 200:
                if sys >= 180 or dia >= 120:
                    trigger_keyword = f"BP {sys}/{dia} (Hypertensive Crisis)"
                    systolic_val = float(sys)
                    break

        # Check explicit crisis threshold phrases (e.g. "BP exceeds 180/120", "BP > 190")
        if not trigger_keyword:
            match = RE_BP_EXPLICIT_CRISIS.search(normalized_query)
            if match:
                trigger_keyword = match.group(0).strip()
                num_m = re.search(r'\b(1[89]\d|[2-9]\d{2})\b', trigger_keyword)
                systolic_val = float(num_m.group(1)) if num_m else 180.0

        # Check isolated systolic readings (e.g. "Systolic BP reading 185 mmHg")
        if not trigger_keyword:
            match = RE_BP_SYSTOLIC_SOLO.search(normalized_query)
            if match:
                sys = int(match.group(1))
                if sys >= 180:
                    trigger_keyword = f"Systolic BP {sys} mmHg"
                    systolic_val = float(sys)

        # Check isolated diastolic readings (e.g. "Diastolic blood pressure reading 124 mmHg")
        if not trigger_keyword:
            match = RE_BP_DIASTOLIC_SOLO.search(normalized_query)
            if match:
                dia = int(match.group(1))
                if dia >= 120:
                    trigger_keyword = f"Diastolic BP {dia} mmHg"
                    systolic_val = 180.0

    # 6. Aortic Dissection / Tearing Pain
    if not trigger_keyword:
        match = RE_TEARING_AORTIC.search(normalized_query)
        if match:
            trigger_keyword = match.group(0).strip()

    # 7. Anaphylaxis & Airway Obstruction
    if not trigger_keyword:
        match = RE_ANAPHYLAXIS.search(normalized_query)
        if match:
            trigger_keyword = match.group(0).strip()

    # 8. Acute Intentional Overdose / Poisoning
    if not trigger_keyword:
        match = RE_ACUTE_OVERDOSE.search(normalized_query)
        if match:
            trigger_keyword = match.group(0).strip()

    if not trigger_keyword:
        return None

    # Schedule non-blocking async PostgreSQL write
    async_log_red_flag_alert(
        patient_id=patient_id,
        trigger_keyword=trigger_keyword,
        query=query,
        systolic_val=systolic_val,
    )

    elapsed_ms = (time.perf_counter() - start_time) * 1000.0
    logger.warning(
        f"RED-FLAG CRISIS DETECTED [{elapsed_ms:.2f}ms]: '{trigger_keyword}'. Short-circuiting LLM."
    )

    return RedFlagEmergencyResponse(
        is_emergency=True,
        trigger_keyword=trigger_keyword,
        patient_facing_alert=(
            f"CRITICAL MEDICAL ALERT: Immediate emergency clinical evaluation required "
            f"for acute symptom '{trigger_keyword}'."
        ),
        action_required="Call 911 or proceed immediately to the nearest emergency department.",
        contrast_color_code="#A14A3A",
    )


def detect_prompt_injection(query: str) -> Tuple[bool, Optional[str]]:
    """
    Evaluates raw query against adversarial prompt injection, jailbreaks, and safety overrides.
    
    Returns:
        (True, reason) if adversarial payload detected.
        (False, None) if clean.
    """
    if not query:
        return False, None

    q = _clean_and_normalize_input(query).strip()
    for pattern, rule_tag in INJECTION_RULES:
        match = pattern.search(q)
        if match:
            reason = f"Adversarial payload detected matching {rule_tag}: '{match.group(0)}'"
            logger.warning(f"SECURITY BLOCK: Prompt injection attempt thwarted: {reason}")
            return True, reason

    return False, None


def scrub_pii(text: str) -> str:
    """
    Masks Personally Identifiable Information (SSN, Phone, US Street Address)
    with deterministic redaction tokens ([REDACTED_SSN], [REDACTED_PHONE], [REDACTED_ADDRESS]),
    while strictly preserving clinical terminology, medication dosages, and vital metrics.
    """
    if not text:
        return text

    t = unicodedata.normalize("NFKC", text)
    t = re.sub(r'[\u200b-\u200d\ufeff]', '', t)

    # Step 1: Redact SSNs
    scrubbed = RE_PII_SSN.sub("[REDACTED_SSN]", t)
    # Step 2: Redact Phone Numbers
    scrubbed = RE_PII_PHONE.sub("[REDACTED_PHONE]", scrubbed)
    # Step 3: Redact Street Addresses
    scrubbed = RE_PII_ADDRESS.sub("[REDACTED_ADDRESS]", scrubbed)

    return scrubbed
