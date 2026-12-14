"""
Dynamic Clinical System Prompt Builder.
Assembles patient-specific system prompts from Neo4j + PostgreSQL at session start.
Cached per patient_id with TTL-based invalidation.
"""

import logging
import time
from typing import Any, Dict, List, Optional
from backend.database.neo4j_client import neo4j_client
from backend.database.postgres import postgres_client

logger = logging.getLogger("caregraph.agent.prompt_builder")

# In-memory cache: patient_id → (prompt_str, timestamp)
_prompt_cache: Dict[str, tuple] = {}
_CACHE_TTL_SECONDS = 300  # 5 minutes

CLINICAL_RULES_TEMPLATE = """[CLINICAL SYSTEM RULES]
You are CareGraph, an autonomous clinical care navigator for post-discharge patients.
Your primary role is polypharmacy safety auditing, vital decompensation tracking, and care navigation.
1. Always ground your advice strictly in the patient's retrieved discharge summary and the pharmacological knowledge graph.
2. For any medication or dietary safety question, you MUST examine both the pharmacological graph interactions and the discharge summary warnings.
3. If an interaction is detected, state the clinical mechanism clearly and specify severity (NONE, LOW, MODERATE, HIGH, CRITICAL).
4. Always cite specific chunk_ids or graph paths supporting your statements.
5. Provide a clear, empathetic, direct patient-facing explanation. Never ask the patient for their medications or conditions—you already have their complete medical chart.
6. When the patient asks about food or diet, answer ONLY about food and diet. Do NOT discuss unrelated medications like NSAIDs or pain relievers.
7. When the patient asks about pain relief, answer ONLY about pain and safe analgesic alternatives.
8. ALWAYS start your response with a clear, definitive recommendation. Never say "Let's check" or ask the patient for information you already have.
"""


async def _fetch_patient_profile(patient_id: str) -> Optional[Dict[str, Any]]:
    """Fetch patient demographics + labs from PostgreSQL."""
    row = await postgres_client.fetchrow(
        "SELECT * FROM patients WHERE patient_id = $1", patient_id
    )
    return dict(row) if row else None


async def _fetch_prescriptions(patient_id: str) -> List[Dict[str, Any]]:
    """Fetch active prescriptions with drug class from Neo4j."""
    cypher = """
    MATCH (p:Patient {id: $pid})-[r:PRESCRIBED]->(m:Medication)
    RETURN m.name AS name, m.class AS class, r.dosage AS dosage, r.freq AS freq
    ORDER BY m.name
    """
    return await neo4j_client.execute_query(cypher, {"pid": patient_id})


async def _fetch_conditions(patient_id: str) -> List[Dict[str, Any]]:
    """Fetch diagnosed conditions from Neo4j."""
    cypher = """
    MATCH (p:Patient {id: $pid})-[:DIAGNOSED_WITH]->(c:Condition)
    RETURN c.name AS name, c.icd10 AS icd10
    """
    return await neo4j_client.execute_query(cypher, {"pid": patient_id})


async def _fetch_known_interactions(patient_id: str) -> List[Dict[str, Any]]:
    """Pre-fetch ALL known interactions for this patient's medication profile."""
    cypher = """
    MATCH (p:Patient {id: $pid})-[:PRESCRIBED]->(m:Medication)-[:CONTAINS]->(a1:ActiveIngredient)
    MATCH (a1)-[r:INTERACTS_WITH]->(a2:ActiveIngredient)
    RETURN DISTINCT a1.name AS ingredient_a, a2.name AS ingredient_b,
           r.severity AS severity, r.mechanism AS mechanism
    ORDER BY CASE r.severity
        WHEN 'CRITICAL' THEN 0
        WHEN 'HIGH' THEN 1
        WHEN 'MODERATE' THEN 2
        ELSE 3
    END
    """
    return await neo4j_client.execute_query(cypher, {"pid": patient_id})


async def _fetch_contraindications(patient_id: str) -> List[Dict[str, Any]]:
    """Pre-fetch known contraindications between patient's conditions and any medications."""
    cypher = """
    MATCH (p:Patient {id: $pid})-[:DIAGNOSED_WITH]->(c:Condition)
    MATCH (m:Medication)-[r:CONTRAINDICATED_IN]->(c)
    RETURN DISTINCT m.name AS medication, c.name AS condition,
           r.reason AS reason
    """
    return await neo4j_client.execute_query(cypher, {"pid": patient_id})


async def _fetch_dietary_warnings(patient_id: str) -> str:
    """Fetch dietary and contraindication sections from discharge chunks."""
    rows = await postgres_client.fetch(
        """SELECT content FROM patient_discharge_chunks
           WHERE patient_id = $1
             AND (section_header ILIKE '%dietary%'
               OR section_header ILIKE '%contraindicated%'
               OR section_header ILIKE '%warning%')
           ORDER BY chunk_index""",
        patient_id
    )
    return "\n\n".join(row["content"] for row in rows)


async def build_patient_prompt(patient_id: str, force_refresh: bool = False) -> str:
    """
    Assembles a complete clinical system prompt dynamically from Neo4j + PostgreSQL.
    Returns the full prompt string ready for the system message.
    Uses an in-memory cache with 5-minute TTL.
    """
    # Check cache
    if not force_refresh and patient_id in _prompt_cache:
        cached_prompt, cached_time = _prompt_cache[patient_id]
        if (time.time() - cached_time) < _CACHE_TTL_SECONDS:
            logger.debug(f"Prompt cache HIT for patient {patient_id}")
            return cached_prompt

    logger.info(f"Building dynamic system prompt for patient {patient_id}...")
    profile = await _fetch_patient_profile(patient_id)
    if not profile:
        logger.warning(f"Patient {patient_id} not found in PostgreSQL. Using minimal prompt.")
        return CLINICAL_RULES_TEMPLATE + f"\n[PATIENT]\nPatient ID: {patient_id} — profile not found in database.\n"

    meds = await _fetch_prescriptions(patient_id)
    conditions = await _fetch_conditions(patient_id)
    interactions = await _fetch_known_interactions(patient_id)
    contraindications = await _fetch_contraindications(patient_id)
    dietary_text = await _fetch_dietary_warnings(patient_id)

    # --- Build prompt ---
    lines = [CLINICAL_RULES_TEMPLATE]

    # Patient baseline
    lines.append(f"[PATIENT BASELINE CHART SUMMARY]")
    lines.append(f"Patient ID: {patient_id} | {profile['name']} (Age {profile['age']}, {profile['gender']})")
    lines.append(f"Primary Condition: {profile['primary_condition']}")
    lines.append(f"Baseline Labs: eGFR {profile['egfr']} mL/min/1.73m2, Serum K+ {profile['baseline_potassium']} mEq/L")

    # Active prescriptions
    lines.append("\n[ACTIVE PRESCRIPTIONS]")
    if meds:
        for i, med in enumerate(meds, 1):
            lines.append(f"{i}. {med['name']} {med.get('dosage', '')} {med.get('freq', '')} ({med.get('class', '')})")
    else:
        lines.append("No active prescriptions found in knowledge graph.")

    # Diagnosed conditions
    lines.append("\n[DIAGNOSED CONDITIONS]")
    if conditions:
        for cond in conditions:
            lines.append(f"- {cond['name']} (ICD-10: {cond.get('icd10', 'N/A')})")
    else:
        lines.append("No conditions found in knowledge graph.")

    # Known drug interactions
    if interactions:
        lines.append("\n[KNOWN DRUG INTERACTIONS FOR THIS PATIENT]")
        for ix in interactions:
            lines.append(
                f"- {ix['ingredient_a']} <-> {ix['ingredient_b']}: "
                f"Severity={ix['severity']}. {ix['mechanism']}"
            )

    # Contraindications
    if contraindications:
        lines.append("\n[CONTRAINDICATED MEDICATIONS FOR THIS PATIENT'S CONDITIONS]")
        for ci in contraindications:
            lines.append(f"- {ci['medication']} is CONTRAINDICATED in {ci['condition']}: {ci['reason']}")

    # Dietary & safety warnings from discharge summary
    if dietary_text:
        lines.append(f"\n[DIETARY & SAFETY WARNINGS FROM DISCHARGE SUMMARY]\n{dietary_text}")

    prompt = "\n".join(lines)

    # Cache it
    _prompt_cache[patient_id] = (prompt, time.time())
    logger.info(f"Dynamic prompt built for {patient_id}: {len(prompt)} chars, {len(meds)} meds, {len(interactions)} interactions")
    return prompt


async def get_patient_medication_names(patient_id: str) -> List[str]:
    """Returns list of active medication names for candidate entity injection."""
    meds = await _fetch_prescriptions(patient_id)
    return [m["name"] for m in meds]


def invalidate_prompt_cache(patient_id: str = None):
    """Invalidate cached prompts. If patient_id is None, clear all."""
    if patient_id:
        _prompt_cache.pop(patient_id, None)
    else:
        _prompt_cache.clear()

