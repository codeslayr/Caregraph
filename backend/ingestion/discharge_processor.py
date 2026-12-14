import asyncio
import logging
import re
from datetime import date
from typing import List, Dict, Any
import httpx
from backend.config import settings
from backend.database.postgres import postgres_client
from backend.ingestion.synthetic_patient import PATIENT_METADATA, DISCHARGE_SUMMARY_TEXT

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("caregraph.discharge_processor")

async def get_embedding(text: str) -> List[float]:
    """Fetch 768-dim dense embedding from local Ollama nomic-embed-text."""
    url = f"{settings.OLLAMA_RAW_URL}/api/embeddings"
    payload = {
        "model": settings.OLLAMA_EMBED_MODEL,
        "prompt": text
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.post(url, json=payload)
        response.raise_for_status()
        data = response.json()
        return data["embedding"]

def parse_section_aware_chunks(text: str, patient_id: str = "PT-HF-8821") -> List[Dict[str, Any]]:
    """Parse EHR document into structured section-aware clinical chunks."""
    section_pattern = re.compile(r'\[SECTION:\s*([^\]]+)\](.*?)(?=\[SECTION:|$)', re.DOTALL)
    matches = section_pattern.findall(text)
    
    # If no [SECTION: ...] headers found, treat as general discharge document
    if not matches:
        paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
        if not paragraphs:
            paragraphs = [text.strip()]
        matches = [(f"DISCHARGE_NOTE_{i+1}", p) for i, p in enumerate(paragraphs)]

    chunks = []
    chunk_idx = 0
    clean_pid = patient_id.replace("-", "_").upper()
    for header, body in matches:
        clean_header = re.sub(r'[^A-Za-z0-9_]', '_', header.strip()).upper()
        clean_body = body.strip()
        if not clean_body:
            continue
            
        if patient_id == "PT-HF-8821":
            chunk_id = f"CHUNK_{clean_header}_{chunk_idx:02d}"
        else:
            chunk_id = f"CHUNK_{clean_pid}_{clean_header}_{chunk_idx:02d}"

        chunks.append({
            "chunk_id": chunk_id,
            "section_header": header.strip(),
            "content": f"Section: {header.strip()}\n\n{clean_body}",
            "chunk_index": chunk_idx,
            "metadata": {
                "section": header.strip(),
                "patient_id": patient_id,
                "token_length_approx": len(clean_body.split()),
                "doc_type": "discharge_summary"
            }
        })
        chunk_idx += 1
    return chunks

async def ingest_patient_document(
    patient_id: str,
    patient_metadata: Dict[str, Any],
    discharge_text: str
):
    """Ingests and indexes arbitrary patient metadata and discharge summary chunks into PostgreSQL + pgvector."""
    logger.info(f"Ingesting document for patient {patient_id}...")
    await postgres_client.init_schema()

    patient_query = """
    INSERT INTO patients (
        patient_id, name, age, gender, egfr, baseline_potassium, 
        primary_condition, discharge_date, summary
    ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8::date, $9)
    ON CONFLICT (patient_id) DO UPDATE SET
        name = EXCLUDED.name,
        age = EXCLUDED.age,
        gender = EXCLUDED.gender,
        egfr = EXCLUDED.egfr,
        baseline_potassium = EXCLUDED.baseline_potassium,
        primary_condition = EXCLUDED.primary_condition,
        discharge_date = EXCLUDED.discharge_date,
        summary = EXCLUDED.summary;
    """
    discharge_date_val = patient_metadata.get("discharge_date")
    if isinstance(discharge_date_val, str):
        discharge_date_val = date.fromisoformat(discharge_date_val)
    elif not discharge_date_val:
        discharge_date_val = date.today()

    await postgres_client.execute(
        patient_query,
        patient_id,
        patient_metadata.get("name", "Unknown Patient"),
        int(patient_metadata.get("age", 50)),
        patient_metadata.get("gender", "Unknown"),
        float(patient_metadata.get("egfr", 60.0)),
        float(patient_metadata.get("baseline_potassium", 4.0)),
        patient_metadata.get("primary_condition", "General Care"),
        discharge_date_val,
        patient_metadata.get("summary", "")
    )

    chunks = parse_section_aware_chunks(discharge_text, patient_id=patient_id)
    logger.info(f"Generated {len(chunks)} clinical sections for patient {patient_id}.")

    chunk_insert_query = """
    INSERT INTO patient_discharge_chunks (
        chunk_id, patient_id, section_header, content, chunk_index, metadata, embedding
    ) VALUES ($1, $2, $3, $4, $5, $6::jsonb, $7)
    ON CONFLICT (chunk_id) DO UPDATE SET
        content = EXCLUDED.content,
        metadata = EXCLUDED.metadata,
        embedding = EXCLUDED.embedding;
    """

    for chunk in chunks:
        emb = await get_embedding(chunk["content"])
        import json
        await postgres_client.execute(
            chunk_insert_query,
            chunk["chunk_id"],
            patient_id,
            chunk["section_header"],
            chunk["content"],
            chunk["chunk_index"],
            json.dumps(chunk["metadata"]),
            emb
        )

    logger.info(f"All discharge chunks for patient {patient_id} successfully embedded and indexed into pgvector!")

async def ingest_discharge_summary():
    """Default seeder for Eleanor Vance benchmark patient."""
    await ingest_patient_document(
        PATIENT_METADATA["patient_id"],
        PATIENT_METADATA,
        DISCHARGE_SUMMARY_TEXT
    )

if __name__ == "__main__":
    asyncio.run(ingest_discharge_summary())
