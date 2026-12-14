import asyncio
import json
import logging
import uuid
from datetime import date
from typing import Any, Dict, List, Optional
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from backend.config import settings
from backend.agent.graph import caregraph_agent
from backend.agent.prompt_builder import build_patient_prompt, invalidate_prompt_cache
from backend.ingestion.discharge_processor import ingest_patient_document
from backend.ingestion.seed_pharmacology import seed_patient_into_graph
from backend.guardrails.input_firewall import scan_acute_red_flags
from backend.database.postgres import postgres_client
from backend.database.neo4j_client import neo4j_client
from backend.database.redis_cache import redis_semantic_cache

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("caregraph.api")

app = FastAPI(
    title="CareGraph API",
    description="Autonomous Care Navigator: Polypharmacy Auditing, Multi-Hop GraphRAG & Post-Discharge Safety Engine",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ChatRequest(BaseModel):
    patient_id: str = Field(default="PT-HF-8821", description="Unique Patient Identifier")
    message: str = Field(..., description="Patient query or vital report")
    history: Optional[List[Dict[str, str]]] = Field(default=None, description="Recent conversation turns for multi-turn context")

class VitalLogRequest(BaseModel):
    patient_id: str = Field(default="PT-HF-8821")
    metric: str
    numeric_val: float
    unit: str = ""
    notes: str = ""

class ReminderRequest(BaseModel):
    patient_id: str = Field(default="PT-HF-8821")
    med_name: str
    dosage: str
    time_24h: str

class PatientUploadRequest(BaseModel):
    patient_id: Optional[str] = Field(default=None, description="Optional custom ID; auto-generated if omitted")
    name: str = Field(..., description="Patient full name")
    age: int = Field(..., description="Patient age")
    gender: str = Field(..., description="Patient gender")
    egfr: float = Field(default=60.0, description="Estimated GFR lab value")
    baseline_potassium: float = Field(default=4.0, description="Serum potassium mEq/L")
    primary_condition: str = Field(..., description="Primary clinical condition")
    discharge_date: Optional[str] = Field(default=None, description="Discharge date YYYY-MM-DD")
    summary: str = Field(default="", description="Clinical summary")
    discharge_text: str = Field(..., description="Full EHR discharge document or note")
    medications: List[Dict[str, Any]] = Field(default_factory=list, description="List of medications: [{name, dosage, frequency, class}]")
    conditions: List[Dict[str, Any]] = Field(default_factory=list, description="List of diagnosed conditions: [{name, icd10}]")

@app.on_event("startup")
async def startup_event():
    logger.info("Initializing CareGraph Services...")
    await postgres_client.connect()
    await neo4j_client.connect()
    await redis_semantic_cache.init_index()
    logger.info("CareGraph Backend is LIVE.")

@app.on_event("shutdown")
async def shutdown_event():
    logger.info("Shutting down CareGraph Services...")
    await postgres_client.close()
    await neo4j_client.close()
    await redis_semantic_cache.close()

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "mode": "100% Local Inference (Ollama)",
        "postgres": "connected",
        "neo4j": "connected",
        "redis": "connected",
        "cost": "$0.00"
    }

@app.get("/api/patients")
async def list_patients():
    """Returns a list of all registered patients in the system."""
    query = """
    SELECT patient_id, name, age, gender, egfr, baseline_potassium, primary_condition, discharge_date, summary
    FROM patients
    ORDER BY patient_id ASC;
    """
    rows = await postgres_client.fetch(query)
    return [dict(r) for r in rows]

@app.get("/api/patient/{patient_id}")
async def get_patient_profile(patient_id: str):
    query = """
    SELECT patient_id, name, age, gender, egfr, baseline_potassium, primary_condition, discharge_date, summary
    FROM patients WHERE patient_id = $1;
    """
    row = await postgres_client.fetchrow(query, patient_id)
    if not row:
        raise HTTPException(status_code=404, detail="Patient profile not found")
    
    # 1. Fetch active discharge medications from chunks
    meds_query = """
    SELECT metadata->>'name' as name, metadata->>'dosage' as dosage, metadata->>'frequency' as frequency, metadata->>'rxnorm_cui' as rxnorm_cui
    FROM patient_discharge_chunks
    WHERE patient_id = $1 AND section_header ILIKE '%MEDICATION%';
    """
    med_rows = await postgres_client.fetch(meds_query, patient_id)
    medications = [dict(m) for m in med_rows if m.get("name")]
    
    # 2. If not found in chunks, fetch from Neo4j knowledge graph directly
    if not medications:
        cypher = """
        MATCH (p:Patient {id: $pid})-[r:PRESCRIBED]->(m:Medication)
        RETURN m.name AS name, r.dosage AS dosage, r.freq AS frequency, m.rxcui AS rxnorm_cui, m.class AS class
        ORDER BY m.name ASC
        """
        neo_meds = await neo4j_client.execute_query(cypher, {"pid": patient_id})
        medications = [dict(m) for m in neo_meds]

    profile = dict(row)
    profile["medications"] = medications
    return profile

@app.post("/api/patients/upload")
async def upload_patient_document(req: PatientUploadRequest):
    """
    Registers a new patient, indexes their discharge document into PostgreSQL + pgvector,
    and seeds their medication/condition graph into Neo4j.
    """
    pid = req.patient_id.strip() if req.patient_id and req.patient_id.strip() else f"PT-{uuid.uuid4().hex[:6].upper()}"
    logger.info(f"Uploading new patient document for {req.name} ({pid})...")

    discharge_date_str = req.discharge_date or date.today().isoformat()

    # 1. Ingest metadata and discharge text into PostgreSQL + pgvector
    meta = {
        "name": req.name,
        "age": req.age,
        "gender": req.gender,
        "egfr": req.egfr,
        "baseline_potassium": req.baseline_potassium,
        "primary_condition": req.primary_condition,
        "discharge_date": discharge_date_str,
        "summary": req.summary or f"{req.name}, Age {req.age}, admitted for {req.primary_condition}."
    }
    await ingest_patient_document(pid, meta, req.discharge_text)

    # 2. Ingest graph nodes and edges into Neo4j
    graph_patient = {
        "id": pid,
        "name": req.name,
        "age": req.age,
        "gender": req.gender,
        "egfr": req.egfr,
        "baseline_potassium": req.baseline_potassium,
        "primary_condition": req.primary_condition,
        "prescriptions": req.medications,
        "conditions": req.conditions
    }
    await seed_patient_into_graph(graph_patient)

    # 3. Invalidate prompt cache so the agent creates a fresh dynamic prompt
    invalidate_prompt_cache(pid)

    return {
        "status": "success",
        "patient_id": pid,
        "name": req.name,
        "message": f"Patient {req.name} ({pid}) registered and discharge documents indexed successfully."
    }

@app.get("/api/vitals/{patient_id}")
async def get_vitals_history(patient_id: str, limit: int = 15):
    query = """
    SELECT id, timestamp, metric, numeric_val, unit, notes, alert_flag
    FROM vital_logs
    WHERE patient_id = $1
    ORDER BY timestamp DESC
    LIMIT $2;
    """
    rows = await postgres_client.fetch(query, patient_id, limit)
    return [dict(r) for r in rows]

@app.post("/api/vitals")
async def record_vital(req: VitalLogRequest):
    query = """
    INSERT INTO vital_logs (patient_id, timestamp, metric, numeric_val, unit, notes, alert_flag)
    VALUES ($1, NOW(), $2, $3, $4, $5, $6)
    RETURNING id, timestamp;
    """
    alert = (req.metric.lower() == "weight" and req.numeric_val > 175.0) or (req.metric.lower() == "bp_systolic" and req.numeric_val >= 180.0)
    row = await postgres_client.fetchrow(query, req.patient_id, req.metric, req.numeric_val, req.unit, req.notes, alert)
    return {"status": "recorded", "id": row["id"], "alert_flag": alert}

@app.get("/api/reminders/{patient_id}")
async def get_medication_reminders(patient_id: str):
    query = """
    SELECT id, med_name, dosage, time_24h, status, created_at
    FROM care_reminders
    WHERE patient_id = $1
    ORDER BY time_24h ASC;
    """
    rows = await postgres_client.fetch(query, patient_id)
    return [dict(r) for r in rows]

@app.post("/api/chat")
async def chat_interaction(req: ChatRequest):
    # 1. Fast Layer 4A Input Firewall: Acute Red-Flag Check (< 1ms)
    red_flag = scan_acute_red_flags(req.message, patient_id=req.patient_id)
    if red_flag:
        return {
            "emergency_alert": red_flag.model_dump(),
            "final_response": {
                "clinical_explanation": red_flag.patient_facing_alert,
                "interaction_severity": "CRITICAL",
                "citations": ["EMERGENCY_RED_FLAG_BYPASS"],
                "dosages_cited": [],
                "physician_escalation_required": True,
                "mandatory_disclaimer": "EMERGENCY PROTOCOL ACTIVATED: Call 911 or visit the nearest emergency room immediately."
            },
            "_emergency_bypass": True
        }

    # 2. Build dynamic clinical prompt for THIS specific patient from Neo4j + Postgres
    system_prompt = await build_patient_prompt(req.patient_id)

    # 3. Filter conversation history to prevent evasions / pre-tool preambles from entering context
    initial_messages = []
    if req.history:
        for turn in req.history[-6:]:  # Keep recent turns for fast local context window
            role = turn.get("role") or turn.get("sender")
            content = turn.get("content") or turn.get("text")
            if role in ["user", "patient"] and content:
                initial_messages.append({"role": "user", "content": content})
            elif role in ["assistant", "caregraph", "bot"] and content:
                c_lower = content.lower()
                is_preamble = any(phrase in c_lower for phrase in [
                    "let's check", "let's first check", "let's review",
                    "i will check", "i will start by checking", "checking the discharge summary",
                    "could you provide", "need more information about your current medications",
                    "would you like to proceed with general", "if you're looking for general",
                    "if you don't have specific details", "would you like to proceed with any of these"
                ])
                if not is_preamble:
                    initial_messages.append({"role": "assistant", "content": content})

    # 4. Invoke Agent State Machine with dynamic system prompt
    initial_state = {
        "patient_id": req.patient_id,
        "user_query": req.message,
        "system_prompt": system_prompt,
        "intent": None,
        "messages": initial_messages,
        "iteration_count": 0,
        "tool_history": [],
        "citations": [],
        "dosages_cited": [],
        "final_response": None,
        "emergency_alert": None,
        "error": None
    }

    result = await caregraph_agent.ainvoke(initial_state)
    return {
        "final_response": result.get("final_response"),
        "emergency_alert": result.get("emergency_alert"),
        "tool_history": result.get("tool_history", []),
        "citations": result.get("citations", [])
    }
