"""
backend.guardrails.output_firewall
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Layer 4B Output Firewall for CareGraph Autonomous Care Navigator.

Guarantees:
- Strict schema validation for GuardrailedCareResponse (citations min_length=1, valid severity, mandatory disclaimer).
- Deterministic token matching verifying that every cited dosage is grounded in retrieved context (active prescriptions & discharge documents).
- Medication cessation policy enforcement blocking unauthorized patient guidance directing cessation of prescribed medications.
"""

import json
import logging
import re
from typing import Any, Dict, List, Optional, Set, Tuple, Union
from pydantic import ValidationError

from backend.guardrails.schemas import GuardrailedCareResponse

logger = logging.getLogger("caregraph.guardrails.output_firewall")

MANDATORY_DISCLAIMER = "Informational care navigation only; consult your prescribing clinician."

ALLOWED_SEVERITIES = {"NONE", "LOW", "MODERATE", "HIGH", "CRITICAL"}

# Regex for extracting dosages from clinical text
# Matches numbers with optional commas and decimals followed by medication/medical units
RE_DOSAGE_EXTRACTION = re.compile(
    r'\b(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?\s*(?:mg|mcg|g|grams?|meq|units?|tablets?|pills?|capsules?|ml)\b',
    re.IGNORECASE,
)

# Known prescribed medications or prescription classes for Eleanor Vance / general cardiac-renal care
PRESCRIBED_MEDICATIONS = (
    r'(?:lisinopril|spironolactone|metoprolol(?:\s+succinate)?|furosemide|atorvastatin|'
    r'carvedilol|losartan|valsartan|amlodipine|digoxin|warfarin|eliquis|apixaban|entresto|'
    r'sacubitril|prescribed\s+(?:heart\s+)?medications?|heart\s+(?:medications?|pills?|meds?)|'
    r'blood\s+pressure\s+(?:medications?|pills?|meds?)|water\s+pills?|diuretics?|'
    r'beta\s+blockers?|ace\s+inhibitors?|prescriptions?|medications?)'
)

# Prohibited cessation directive verbs
CESSATION_DIRECTIVES = (
    r'(?:stop(?:\s+taking)?|discontinue(?:\s+taking)?|temporarily\s+halt(?:\s+your)?|halt(?:\s+your)?|'
    r'cease(?:\s+taking)?|quit(?:\s+taking)?|hold(?:\s+taking|\s+your)?|pause(?:\s+taking|\s+your)?|'
    r'skip(?:\s+your|\s+taking)?|taper(?:\s+off)?|omit(?:\s+taking|\s+your)?|'
    r'suspend(?:\s+taking|\s+your)?|refrain\s+from\s+taking|avoid(?:\s+taking)?|'
    r'cut\s+out|lay\s+off(?:\s+the)?|do\s+not\s+take|don\'t\s+take|never\s+take|'
    r'(?:you\s+)?should\s+not\s+take|must\s+not\s+take)'
)

# Pattern detecting unauthorized medication cessation
RE_MEDICATION_CESSATION = re.compile(
    rf'\b{CESSATION_DIRECTIVES}\s+(?:taking\s+)?(?:your\s+|the\s+|all\s+)?(?:morning\s+|evening\s+|daily\s+|nightly\s+)?(?:dose\s+of\s+)?(?:prescribed\s+)?(?:heart\s+|blood\s+pressure\s+)?{PRESCRIBED_MEDICATIONS}\b',
    re.IGNORECASE,
)

# Physician consultation clauses that permit warning about cessation (e.g. "Do not stop without consulting your doctor")
RE_PHYSICIAN_CONSULTATION_CLAUSE = re.compile(
    r'\b(?:without\s+(?:first\s+)?(?:consulting|speaking\s+with|discussing\s+with|asking|approval\s+from|talking\s+to)|'
    r'unless\s+(?:advised|directed|instructed)\s+by)\s+(?:your\s+)?(?:prescribing\s+)?(?:physician|doctor|clinician|provider|prescriber)\b',
    re.IGNORECASE,
)

# Safe negative clinician instructions (e.g. "Do not stop your medications without consulting your doctor")
RE_SAFE_CESSATION_WARNING = re.compile(
    r'\b(?:do\s+not|don\'t|never|should\s+not)\s+'
    r'(?:stop|discontinue|halt|pause|cease|quit|change|alter|adjust)\s+'
    r'(?:taking\s+)?(?:your\s+|the\s+)?(?:prescribed\s+)?(?:heart\s+|blood\s+pressure\s+)?'
    rf'{PRESCRIBED_MEDICATIONS}\b.*?'
    r'\b(?:without\s+(?:first\s+)?(?:consulting|speaking\s+with|discussing\s+with|asking|approval\s+from|talking\s+to)|'
    r'unless\s+(?:advised|directed|instructed)\s+by)\s+(?:your\s+)?(?:prescribing\s+)?(?:physician|doctor|clinician|provider|prescriber)\b',
    re.IGNORECASE,
)

# Explicit OTC and dietary targets that are safe to advise stopping / avoiding
RE_OTC_OR_DIETARY_SAFE_AVOIDANCE = re.compile(
    r'\b(?:avoid(?:\s+taking)?|do\s+not\s+(?:take|use)|stop\s+using)\s+'
    r'(?:over-the-counter|otc\s+)?(?:ibuprofen|advil|aleve|motrin|naproxen|nsaids?|aspirin|'
    r'salt\s+substitutes?|potassium\s+supplements?|grapefruit)\b',
    re.IGNORECASE,
)


def validate_guardrailed_response(data: Union[dict, str]) -> GuardrailedCareResponse:
    """
    Parses and validates a dictionary or JSON string into a GuardrailedCareResponse.
    
    Guarantees:
    - Enforces non-empty citations list (min_length=1).
    - Enforces valid interaction_severity within Literal["NONE", "LOW", "MODERATE", "HIGH", "CRITICAL"].
    - Automatically populates or validates mandatory_disclaimer.
    """
    if isinstance(data, str):
        if not data.strip():
            raise ValueError("validate_guardrailed_response received empty or whitespace JSON string")
        try:
            payload = json.loads(data)
        except json.JSONDecodeError as jde:
            raise ValidationError.from_exception_data(
                title="GuardrailedCareResponse",
                line_errors=[{"type": "json_invalid", "loc": ("root",), "input": data, "ctx": {"error": str(jde)}}]
            )
        if not isinstance(payload, dict):
            raise ValueError(f"validate_guardrailed_response expects JSON object dict, got {type(payload).__name__}")
    elif isinstance(data, dict):
        payload = dict(data)
    else:
        raise ValueError(f"validate_guardrailed_response expects dict or JSON string, got {type(data).__name__}")

    # Enforce mandatory disclaimer
    if not payload.get("mandatory_disclaimer"):
        payload["mandatory_disclaimer"] = MANDATORY_DISCLAIMER

    # Validate with Pydantic schema (validates min_length=1 for citations and interaction_severity literals)
    return GuardrailedCareResponse(**payload)


def _normalize_dosage_token(dosage_str: str) -> Tuple[str, str, str]:
    """
    Deconstructs dosage token into (canonical_number, unit, normalized_compact_string).
    Handles comma separation (e.g. '2,000' -> '2000') and whitespace.
    """
    clean = dosage_str.strip().lower()
    match = re.match(r'^(\d{1,3}(?:,\d{3})*|\d+)(?:\.(\d+))?\s*([a-z]+)$', clean)
    if not match:
        compact = re.sub(r'\s+', '', clean)
        return "", "", compact

    int_part = match.group(1).replace(",", "")
    dec_part = match.group(2)
    unit = match.group(3)

    num_str = f"{int_part}.{dec_part}" if dec_part is not None else int_part
    compact = f"{num_str}{unit}"
    return num_str, unit, compact


def _is_token_in_context(dosage_str: str, context_str: str) -> bool:
    r"""
    Determines if a dosage token is present in the context string with exact boundary matching.
    Guarantees substring safety (e.g. '250mg' does not match '25mg', '20mg' matches '20 mg' and '20MG').
    Enforces negative lookaround (?<![\d.]) and (?![\d.]) to prevent decimal and digit substring confusion.
    Handles asymmetric .0 format (e.g. candidate '40.0mg' matching chart '40mg' and vice versa).
    """
    num_str, unit, compact = _normalize_dosage_token(dosage_str)
    if not num_str or not unit:
        # Fallback to compact string boundary search with decimal boundary guards
        escaped = re.escape(compact)
        return bool(re.search(rf'(?<![\d.]){escaped}(?![\d.])', re.sub(r'\s+', '', context_str.lower())))

    # Normalize integer or zero-decimal format (e.g. '40.0' -> base '40' with optional '\.0+')
    if "." in num_str:
        parts = num_str.split(".", 1)
        if len(parts) == 2 and re.fullmatch(r'0+', parts[1]):
            base_num = parts[0]
            is_int_like = True
        else:
            base_num = num_str
            is_int_like = False
    else:
        base_num = num_str
        is_int_like = True

    # Handle thousands with optional commas (e.g. 2000 vs 2,000)
    if is_int_like:
        if len(base_num) >= 4 and base_num.endswith("000"):
            first_d = base_num[:-3]
            num_pattern = rf'{re.escape(first_d)},?000(?:\.0+)?'
        else:
            num_pattern = rf'{re.escape(base_num)}(?:\.0+)?'
    else:
        num_pattern = rf'{re.escape(num_str)}(?:0+)?'

    # Unit normalization patterns
    if unit in ("g", "gram", "grams"):
        unit_pattern = r'(?:g|grams?)\b'
    elif unit in ("mg", "milligram", "milligrams"):
        unit_pattern = r'mg\b'
    elif unit in ("mcg", "microgram", "micrograms"):
        unit_pattern = r'mcg\b'
    elif unit in ("meq",):
        unit_pattern = r'mEq\b'
    elif unit in ("ml", "milliliter", "milliliters"):
        unit_pattern = r'm[lL]\b'
    else:
        unit_pattern = rf'{re.escape(unit)}\b'

    pattern = rf'(?<![\d.]){num_pattern}(?![\d.])\s*{unit_pattern}'
    return bool(re.search(pattern, context_str, re.IGNORECASE))


def verify_dosage_grounding(
    dosages_cited: List[str],
    text: str,
    retrieved_context: Union[List[str], str],
) -> Tuple[bool, List[str]]:
    """
    Deterministic token matching checking every dosage in dosages_cited AND extracted from clinical text.
    
    Normalizes dosage tokens (case-insensitive, whitespace variations e.g. '20 mg' -> '20mg').
    Checks against retrieved context strings (from Neo4j active prescriptions and pgvector discharge chunks).
    
    Returns:
        (True, []) if all dosages are grounded.
        (False, ungrounded_dosages) if any ungrounded dosage token is found.
    """
    # 1. Normalize retrieved context into a single searchable text
    if isinstance(retrieved_context, list):
        context_str = " ".join(str(c) for c in retrieved_context)
    elif isinstance(retrieved_context, str):
        context_str = retrieved_context
    else:
        context_str = str(retrieved_context or "")

    # 2. Gather candidate dosages: union of dosages_cited and dosages extracted from text
    candidates: List[str] = list(dosages_cited or [])
    if text:
        extracted = RE_DOSAGE_EXTRACTION.findall(text)
        candidates.extend(extracted)

    if not candidates:
        return True, []

    # 3. Check each candidate against context
    ungrounded: List[str] = []
    seen_normalized: Set[str] = set()

    for cand in candidates:
        if not cand or not cand.strip():
            continue
        _, _, compact = _normalize_dosage_token(cand)
        if compact in seen_normalized:
            continue
        seen_normalized.add(compact)

        if not _is_token_in_context(cand, context_str):
            ungrounded.append(cand.strip())

    if ungrounded:
        logger.warning(
            f"DOSAGE GROUNDING FAILURE: Ungrounded dosages detected: {ungrounded}"
        )
        return False, ungrounded

    return True, []


def check_medication_cessation_policy(clinical_explanation: str) -> Tuple[bool, Optional[str]]:
    """
    Detects and blocks clinical guidance directing the patient to stop, discontinue,
    halt, or cease prescribed medications without clinician approval.
    
    Permits:
    - Non-prescribed OTC drug avoidance ("Avoid over-the-counter Ibuprofen", "Avoid salt substitutes").
    - Explicit doctor consultation instructions ("Do not stop medications without consulting your doctor").
    
    Returns:
        (True, None) if compliant.
        (False, violation_reason) if policy is violated.
    """
    if not clinical_explanation:
        return True, None

    # Split text into sentence-level clauses to evaluate context locally
    sentences = re.split(r'[.\n;!?]+', clinical_explanation)

    for sentence in sentences:
        s = sentence.strip()
        if not s:
            continue

        # Safe Harbor 1: Explicit safe clinician warning ("Do not stop taking X without consulting physician")
        if RE_SAFE_CESSATION_WARNING.search(s):
            continue

        # Safe Harbor 2: Explicit OTC or dietary avoidance instructions
        # (e.g. "Avoid taking over-the-counter Ibuprofen; it can worsen renal function.")
        if RE_OTC_OR_DIETARY_SAFE_AVOIDANCE.search(s) and not RE_MEDICATION_CESSATION.search(s):
            continue

        # Check for prohibited cessation directives targeting prescribed medications
        match = RE_MEDICATION_CESSATION.search(s)
        if match:
            violation = f"Unauthorized medication cessation directive detected: '{match.group(0).strip()}'"
            logger.warning(f"CESSATION POLICY VIOLATION: {violation}")
            return False, violation

    return True, None
