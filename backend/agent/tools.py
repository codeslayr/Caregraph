import logging
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Literal, Optional
from backend.database.neo4j_client import neo4j_client
from backend.database.postgres import postgres_client
from backend.ingestion.discharge_processor import get_embedding

logger = logging.getLogger("caregraph.agent.tools")

async def query_pharmacological_graph(patient_id: str, candidate_entities: List[str]) -> Dict[str, Any]:
    """
    Executes a parameterized Cypher traversal in Neo4j across 1-to-3 hops linking
    the patient's active prescriptions and chronic conditions against queried foods,
    OTC supplements, or new drugs.
    """
    logger.info(f"[Tool: query_pharmacological_graph] Patient: {patient_id}, Entities: {candidate_entities}")
    
    # Check interactions between active prescriptions and queried entities
    cypher_interactions = """
    MATCH (p:Patient {id: $patient_id})-[:PRESCRIBED]->(m:Medication)-[:CONTAINS]->(a1:ActiveIngredient)
    MATCH (target)-[:CONTAINS]->(a2:ActiveIngredient)
    WHERE (target:Medication OR target:FoodOrSupplement)
      AND any(entity IN $entities WHERE toLower(target.name) CONTAINS toLower(entity) OR toLower(a2.name) CONTAINS toLower(entity))
    MATCH (a1)-[r:INTERACTS_WITH]->(a2)
    RETURN DISTINCT
        m.name AS prescribed_medication,
        m.rxcui AS prescribed_rxcui,
        a1.name AS prescribed_ingredient,
        target.name AS queried_entity,
        labels(target)[0] AS entity_type,
        a2.name AS target_ingredient,
        r.severity AS severity,
        r.mechanism AS mechanism,
        elementId(r) AS interaction_edge_id
    """

    # Check contraindications between queried medications and patient conditions
    cypher_contraindications = """
    MATCH (p:Patient {id: $patient_id})-[:DIAGNOSED_WITH]->(c:Condition)
    MATCH (target:Medication)
    WHERE any(entity IN $entities WHERE toLower(target.name) CONTAINS toLower(entity))
    MATCH (target)-[r:CONTRAINDICATED_IN]->(c)
    RETURN DISTINCT
        target.name AS queried_medication,
        target.rxcui AS target_rxcui,
        c.name AS patient_condition,
        c.icd10 AS condition_icd10,
        r.reason AS contraindication_reason,
        elementId(r) AS contraindication_edge_id
    """

    interactions = await neo4j_client.execute_query(cypher_interactions, {
        "patient_id": patient_id,
        "entities": candidate_entities
    })

    contraindications = await neo4j_client.execute_query(cypher_contraindications, {
        "patient_id": patient_id,
        "entities": candidate_entities
    })

    # Patient baseline summary from graph
    patient_query = """
    MATCH (p:Patient {id: $patient_id})-[:PRESCRIBED]->(m:Medication)
    OPTIONAL MATCH (p)-[r:PRESCRIBED]->(m)
    RETURN collect({name: m.name, dosage: r.dosage, freq: r.freq}) AS active_meds
    """
    patient_res = await neo4j_client.execute_query(patient_query, {"patient_id": patient_id})
    active_meds = patient_res[0]["active_meds"] if patient_res else []

    max_severity = "NONE"
    severity_order = {"NONE": 0, "LOW": 1, "MODERATE": 2, "HIGH": 3, "CRITICAL": 4}
    for item in interactions:
        sev = item.get("severity", "LOW")
        if severity_order.get(sev, 0) > severity_order.get(max_severity, 0):
            max_severity = sev

    if contraindications and severity_order.get(max_severity, 0) < severity_order["HIGH"]:
        max_severity = "HIGH"

    citations = []
    for item in interactions:
        if item.get("interaction_edge_id"):
            citations.append(f"neo4j:interaction:{item['prescribed_medication']}_{item['queried_entity']}")
    for item in contraindications:
        if item.get("contraindication_edge_id"):
            citations.append(f"neo4j:contraindication:{item['queried_medication']}_{item['patient_condition']}")

    return {
        "status": "success",
        "patient_id": patient_id,
        "active_prescriptions": active_meds,
        "interactions_detected": interactions,
        "contraindications_detected": contraindications,
        "overall_severity": max_severity,
        "graph_citations": citations
    }

async def search_discharge_documents(patient_id: str, semantic_query: str, top_k: int = 4) -> List[Dict[str, Any]]:
    """
    Queries PostgreSQL pgvector for relevant paragraphs from the patient's
    hospital discharge PDF and OpenFDA drug label warnings.
    """
    logger.info(f"[Tool: search_discharge_documents] Patient: {patient_id}, Query: '{semantic_query}', Top_K: {top_k}")
    emb = await get_embedding(semantic_query)

    sql = """
    SELECT 
        chunk_id, 
        section_header, 
        content,
        metadata,
        1 - (embedding <=> $1) AS cosine_similarity
    FROM patient_discharge_chunks
    WHERE patient_id = $2
    ORDER BY embedding <=> $1 ASC
    LIMIT $3;
    """
    rows = await postgres_client.fetch(sql, emb, patient_id, top_k)
    results = []
    for row in rows:
        meta = row["metadata"]
        if isinstance(meta, str):
            import json
            meta = json.loads(meta)
        results.append({
            "chunk_id": row["chunk_id"],
            "section_header": row["section_header"],
            "content": row["content"],
            "cosine_similarity": float(row["cosine_similarity"]),
            "metadata": meta or {}
        })
    return results

async def log_patient_vital_or_symptom(
    patient_id: str, 
    metric: str, 
    numeric_val: float, 
    notes: str = ""
) -> Dict[str, Any]:
    """
    Inserts a timestamped record into PostgreSQL vital_logs and evaluates clinical alert thresholds
    (e.g., weight increase >= 2.0 lbs in 24 hours or systolic BP >= 160 mmHg).
    """
    logger.info(f"[Tool: log_patient_vital_or_symptom] Patient: {patient_id}, Metric: {metric}, Value: {numeric_val}, Notes: {notes}")
    alert_flag = False
    clinical_alert_message = None
    unit = "unknown"

    metric_clean = metric.lower().strip()

    if "weight" in metric_clean:
        unit = "lbs"
        # Check previous weight within last 24 hours
        prev_weight_sql = """
        SELECT numeric_val, timestamp 
        FROM vital_logs 
        WHERE patient_id = $1 AND metric ILIKE '%weight%'
        ORDER BY timestamp DESC 
        LIMIT 1;
        """
        prev_row = await postgres_client.fetchrow(prev_weight_sql, patient_id)
        if prev_row:
            prev_val = float(prev_row["numeric_val"])
            prev_time = prev_row["timestamp"]
            delta = numeric_val - prev_val
            # If weight increase >= 2.0 lbs in 24h
            if delta >= 2.0 and (datetime.now(timezone.utc) - prev_time) <= timedelta(hours=24):
                alert_flag = True
                clinical_alert_message = (
                    f"CRITICAL VITAL DECOMPENSATION: Rapid weight gain of +{delta:.1f} lbs in 24h "
                    f"(previous {prev_val} lbs -> current {numeric_val} lbs). "
                    "Indicates severe fluid retention / acute decompensation."
                )
            elif delta >= 2.0:
                alert_flag = True
                clinical_alert_message = f"VITAL ALERT: Significant weight increase of +{delta:.1f} lbs detected."
    elif "systolic" in metric_clean or "bp" in metric_clean or "blood_pressure" in metric_clean:
        unit = "mmHg"
        if numeric_val >= 180.0:
            alert_flag = True
            clinical_alert_message = f"HYPERTENSIVE CRISIS: Systolic BP {numeric_val} mmHg >= 180 mmHg requires emergency evaluation."
        elif numeric_val >= 160.0:
            alert_flag = True
            clinical_alert_message = f"STAGE 2 HYPERTENSION ALERT: Systolic BP {numeric_val} mmHg >= 160 mmHg."
    elif "diastolic" in metric_clean:
        unit = "mmHg"
        if numeric_val >= 120.0:
            alert_flag = True
            clinical_alert_message = f"HYPERTENSIVE CRISIS: Diastolic BP {numeric_val} mmHg >= 120 mmHg."
        elif numeric_val >= 100.0:
            alert_flag = True
            clinical_alert_message = f"STAGE 2 HYPERTENSION ALERT: Diastolic BP {numeric_val} mmHg >= 100 mmHg."
    elif "heart_rate" in metric_clean or "hr" in metric_clean or "pulse" in metric_clean:
        unit = "bpm"
        if numeric_val < 50.0 or numeric_val > 110.0:
            alert_flag = True
            clinical_alert_message = f"HEART RATE ALERT: Pulse {numeric_val} bpm outside normal target range (50-110 bpm)."

    insert_sql = """
    INSERT INTO vital_logs (patient_id, metric, numeric_val, unit, notes, alert_flag)
    VALUES ($1, $2, $3, $4, $5, $6)
    RETURNING id, timestamp;
    """
    row = await postgres_client.fetchrow(insert_sql, patient_id, metric_clean, numeric_val, unit, notes, alert_flag)

    return {
        "status": "success",
        "log_id": row["id"],
        "timestamp": row["timestamp"].isoformat(),
        "metric": metric_clean,
        "value": numeric_val,
        "unit": unit,
        "alert_flag": alert_flag,
        "clinical_alert_message": clinical_alert_message
    }

async def manage_medication_schedule(
    patient_id: str, 
    action: Literal["list", "add"], 
    med_name: Optional[str] = None, 
    dosage: Optional[str] = None,
    time_24h: Optional[str] = None
) -> Dict[str, Any]:
    """
    Reads or writes daily medication adherence slots in the care_reminders table.
    """
    logger.info(f"[Tool: manage_medication_schedule] Patient: {patient_id}, Action: {action}, Med: {med_name}, Time: {time_24h}")
    
    if action == "list":
        sql = """
        SELECT id, med_name, dosage, time_24h, status, created_at
        FROM care_reminders
        WHERE patient_id = $1
        ORDER BY time_24h ASC;
        """
        rows = await postgres_client.fetch(sql, patient_id)
        reminders = [dict(r) for r in rows]
        return {
            "status": "success",
            "action": "list",
            "reminders": reminders,
            "count": len(reminders)
        }
    elif action == "add":
        if not med_name or not time_24h:
            return {
                "status": "error",
                "message": "Both med_name and time_24h (e.g. '08:00') are required to add a reminder."
            }
        
        insert_sql = """
        INSERT INTO care_reminders (patient_id, med_name, dosage, time_24h, status)
        VALUES ($1, $2, $3, $4, 'PENDING')
        RETURNING id, created_at;
        """
        row = await postgres_client.fetchrow(insert_sql, patient_id, med_name, dosage or "", time_24h)
        return {
            "status": "success",
            "action": "add",
            "reminder_id": row["id"],
            "med_name": med_name,
            "dosage": dosage or "",
            "time_24h": time_24h,
            "message": f"Successfully set daily dose reminder for {med_name} at {time_24h}."
        }
    else:
        return {"status": "error", "message": f"Unknown action '{action}'"}
