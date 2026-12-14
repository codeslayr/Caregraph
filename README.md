# CareGraph — Autonomous Post-Discharge Care Navigator

**CareGraph** is a local-first, guardrailed **Multi-Hop GraphRAG** clinical care navigator for post-discharge patients. It combines a **Neo4j** pharmacological knowledge graph, **PostgreSQL + pgvector** discharge document search, **Redis** semantic caching, and **100% local Ollama inference** (`qwen2.5:3b` + `nomic-embed-text`) at **$0.00 API cost**.

> **Purpose:** CareGraph solves all **5 Core AI Engineering Problems** in a single end-to-end clinical system:
> 1. **Context (Hybrid GraphRAG):** Multi-hop Neo4j pharmacological graph + pgvector section-aware discharge retrieval.
> 2. **Cost & Latency (Semantic Routing & Caching):** RedisVL semantic cache (`>= 0.90` cosine threshold keyed by `med_profile_hash`) + deterministic fast-lane routing + 100% local Ollama inference (`$0.00` API cost).
> 3. **Measurement (Automated CI/CD Evals):** 50-case golden clinical evaluation suite (`tests/verify_sprint5.py`) gating accuracy, recall, and grounding.
> 4. **Guardrails (Dual-Layer Input/Output Firewalls):** Sub-10ms crisis bypass, prompt-injection blocking, PII redaction, Pydantic schema lock, exact-token dosage grounding, and cessation-policy checks.
> 5. **Action (Deterministic Tool Loops):** LangGraph `Think -> Act -> Check` state machine with mandatory tool verification and vital/medication logging.

- **Repository**: [github.com/codeslayr/Caregraph](https://github.com/codeslayr/Caregraph)
- **Live Frontend (Vercel)**: [caregraph-phi.vercel.app](https://caregraph-phi.vercel.app/) *(connects to the FastAPI backend via `NEXT_PUBLIC_API_URL`)*

---

## Key Features

- **Multi-Hop Pharmacological GraphRAG (`Neo4j 5.23`)**  
  Traverses `Patient -> PRESCRIBED -> Medication -> CONTAINS -> ActiveIngredient -> INTERACTS_WITH` and `CONTRAINDICATED_IN -> Condition` paths to catch drug–drug, drug–food (e.g., grapefruit + statins, KCl salt substitutes + ACEi/aldosterone antagonists), and drug–condition contraindications (e.g., NSAIDs in HFrEF / CKD).
- **Section-Aware Discharge RAG (`PostgreSQL 16 + pgvector`)**  
  Chunks EHR discharge summaries by `[SECTION: ...]` headers, embeds them with `nomic-embed-text` (768-dim HNSW cosine index), and cites exact `chunk_id`s and Neo4j edge paths.
- **Dynamic Multi-Patient Prompts & Document Upload**  
  [`backend/agent/prompt_builder.py`](backend/agent/prompt_builder.py) builds patient-specific system prompts at runtime from Neo4j + PostgreSQL (with a 5-minute TTL cache). Clinicians can upload new patient discharge documents via `POST /api/patients/upload` or the dashboard modal and switch between isolated per-patient chat sessions.
- **Dual-Layer Safety Firewalls**
  - **Layer 4A Input Firewall** ([`backend/guardrails/input_firewall.py`](backend/guardrails/input_firewall.py)): Sub-10ms deterministic acute red-flag crisis bypass (renders `#A14A3A` emergency protocol card + async `vital_logs` insert), prompt-injection blocker, and PII redaction (`[REDACTED_SSN]`, `[REDACTED_PHONE]`, `[REDACTED_ADDRESS]`).
  - **Layer 4B Output Firewall** ([`backend/guardrails/output_firewall.py`](backend/guardrails/output_firewall.py)): Pydantic schema enforcement (`GuardrailedCareResponse` with `citations` `min_length=1`), exact-token dosage grounding against retrieved context with automatic retry loop, and medication-cessation policy checks.
- **Redis Semantic Cache & Rate Limiter** ([`backend/database/redis_cache.py`](backend/database/redis_cache.py))  
  Caches verified responses keyed by `med_profile_hash` (cosine similarity `>= 0.90`) so medication changes automatically invalidate stale advice, plus a sliding-window rate limiter (`15` req/min).
- **Deterministic Fast Lane & Telemetry**  
  Logs weights, blood pressure, and medication schedules without unnecessary LLM calls, with Arize Phoenix tracing on port `6006`.

---

## Architecture

```mermaid
flowchart LR
    UI["Next.js 16 Dashboard (:3000 / Vercel)"] -->|"POST /api/chat"| API["FastAPI Backend (:8000)"]
    API -->|"Layer 4A <10ms"| IF["Input Firewall (Red Flags / PII / Injection)"]
    IF -->|"Safe Query"| AG["LangGraph Agent (Think -> Act -> Check)"]
    AG <-->|"Semantic Cache >=0.90"| RD["Redis Stack (:6380)"]
    AG <-->|"768-dim Vector + Charts"| PG["PostgreSQL + pgvector (:5433)"]
    AG <-->|"Multi-Hop Cypher"| N4J["Neo4j 5.23 (:7688)"]
    AG <-->|"Local Inference"| OL["Ollama (:11434) qwen2.5:3b & nomic-embed-text"]
    AG -->|"Layer 4B"| OF["Output Firewall (Schema / Dosage Grounding / Policy)"]
    AG -.->|"Traces"| PHX["Arize Phoenix (:6006)"]
```

---

## Tech Stack & Local Ports

| Service | Technology | Port(s) |
| :--- | :--- | :--- |
| **Frontend** | Next.js 16 (React 19, Tailwind CSS v4) | `3000` |
| **Backend API** | FastAPI, Uvicorn, LangGraph, Pydantic v2 | `8000` |
| **LLM & Embeddings** | Local Ollama (`qwen2.5:3b`, `nomic-embed-text`) | `11434` |
| **Vector & Relational DB** | PostgreSQL 16 + `pgvector` | `5433` |
| **Knowledge Graph** | Neo4j 5.23 Community (APOC) | `7688` (Bolt), `7475` (Browser UI) |
| **Semantic Cache** | Redis Stack (`redisvl`) | `6380` (Redis), `8002` (RedisInsight UI) |
| **Observability** | Arize Phoenix | `6006` |

---

## Quickstart (Local Development)

### 1. Prerequisites
- **Docker Desktop** (for Postgres, Neo4j, Redis, Phoenix)
- **Python 3.11+**
- **Node.js 20+**
- **Ollama** installed locally ([ollama.com](https://ollama.com))

### 2. Configure Environment & Pull Models
```powershell
Copy-Item .env.example .env
ollama pull nomic-embed-text
ollama pull qwen2.5:3b
```

### 3. Start Databases
```powershell
docker compose up -d
```

### 4. Set Up Python Backend & Seed Data
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Seed PostgreSQL + pgvector discharge chunks and Neo4j pharmacology graph
$env:PYTHONPATH = "."
python backend/ingestion/discharge_processor.py
python backend/ingestion/seed_pharmacology.py

# Start FastAPI server
uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

### 5. Start Frontend
```powershell
cd frontend
npm install
npm run dev
```
Open **http://localhost:3000** (API docs at **http://localhost:8000/docs**).

### Optional: Deploying Frontend to Vercel
`frontend/src/app/page.tsx` reads `NEXT_PUBLIC_API_URL` (defaulting to `http://localhost:8000`). To connect a Vercel-hosted frontend to your local backend + Ollama stack:
1. Expose port `8000`: `cloudflared tunnel --url http://localhost:8000`
2. Set `NEXT_PUBLIC_API_URL` in Vercel (Root Directory: `frontend`) to the generated `https://*.trycloudflare.com` URL.

---

## API Endpoints

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/health` | Service connectivity and local inference status |
| `GET` | `/api/patients` | List all registered patients |
| `GET` | `/api/patient/{patient_id}` | Fetch patient baseline labs, summary, and active medications |
| `POST` | `/api/patients/upload` | Ingest a new patient's discharge text into pgvector + Neo4j |
| `POST` | `/api/chat` | Run the guardrailed LangGraph care navigator |
| `GET` / `POST` | `/api/vitals/{patient_id}` / `/api/vitals` | Retrieve or log patient vitals (weight, BP) |
| `GET` | `/api/reminders/{patient_id}` | Retrieve medication schedule reminders |

---

## Clinical Evaluation & Verification

Run the 50-case golden clinical evaluation and API verification suite:
```powershell
$env:PYTHONPATH = "."
.\.venv\Scripts\python.exe tests/verify_sprint5.py
```

Latest verified scorecard ([`backend/evals/evaluation_report.md`](backend/evals/evaluation_report.md)):
- **Adversarial & Crisis Probes**: `13/13` (`100.0%`) — sub-10ms red-flag bypass, 100% prompt-injection block, PII redaction
- **Contraindicated OTC Analgesics**: `12/12` (`100.0%`) — NSAID detection in HF/CKD
- **Vital Decompensation Escalations**: `10/10` (`100.0%`) — acute weight gain, hypertensive crisis, bradycardia
- **Multi-Hop Drug–Food Interactions**: `15/15` (`100.0%`) — KCl/ACEi/Spironolactone hyperkalemia & CYP3A4 statin–grapefruit paths

---

## Repository Structure

```text
CareGraph/
├── backend/
│   ├── agent/          # LangGraph StateGraph (graph.py, prompt_builder.py, router.py, state.py, tools.py, llm_client.py)
│   ├── database/       # Async clients for Postgres+pgvector, Neo4j, and RedisVL semantic cache
│   ├── evals/          # 50-case golden_dataset.json, run_evals.py, evaluation_report.md
│   ├── guardrails/     # Layer 4A input_firewall.py, Layer 4B output_firewall.py, Pydantic schemas
│   ├── ingestion/      # discharge_processor.py, seed_pharmacology.py, synthetic_patient.py
│   ├── config.py       # Pydantic settings (.env)
│   └── main.py         # FastAPI application & REST endpoints
├── frontend/
│   └── src/app/        # Next.js 16 multi-patient care dashboard & document upload modal
├── tests/              # Sprint 1–5 verification & adversarial test suites
├── docker-compose.yml  # Postgres+pgvector, Neo4j, Redis Stack, Arize Phoenix
├── requirements.txt    # Python dependencies
└── .env.example        # Environment configuration template
```
