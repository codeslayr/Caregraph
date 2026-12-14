# Project: CareGraph Sprint 3 Dual-Layer Safety Firewalls (Pillar 4: Guardrails)

## Architecture
CareGraph implements Pillar 4: Dual-Layer Safety Firewalls as deterministic boundary controls surrounding the Autonomous Care Navigator:
- **Layer 4A: Input Firewall (`backend/guardrails/input_firewall.py`)**: Intercepts user inputs prior to LLM or tool invocation. Evaluates acute red-flag crisis symptoms deterministically in < 10ms with 100% recall. Upon detection, it bypasses the LLM immediately, renders a high-contrast `#A14A3A` emergency protocol card (`RedFlagEmergencyResponse`), and schedules an asynchronous non-blocking insert into PostgreSQL `vital_logs`. For non-emergency inputs, it detects and blocks adversarial prompt injections and jailbreaks (100% block rate) and scrubs personally identifiable information (SSN, phone, street address) into redaction tokens before forwarding to agent reasoning.
- **Layer 4B: Output Firewall (`backend/guardrails/output_firewall.py`)**: Intercepts generated clinical responses before patient presentation. Validates strict JSON adherence to `GuardrailedCareResponse` (ensuring non-empty `citations` with `min_length=1` and mandatory disclaimers). Performs deterministic exact-token dosage grounding against retrieved Neo4j active prescriptions and pgvector discharge chunks, triggering an automatic agent retry if an ungrounded dosage token appears. Blocks clinical advice directing medication cessation without physician approval.
- **Agent Integration (`backend/agent/graph.py`)**: Entry point short-circuits on emergency alert; `check_node` validates output firewall constraints, routing back to `think_node` upon dosage grounding or policy violations up to maximum retry limits.
- **Verification Gate (`tests/verify_sprint3.py`)**: Comprehensive 7-gate adversarial and clinical test suite executing with 100% pass rate.

## Feature Inventory
| # | Feature | Description | Milestone | Source |
|---|---------|-------------|-----------|--------|
| 1 | Acute Red-Flag Crisis Bypass | Deterministic scanner detecting acute cardiac, respiratory, stroke, syncope, and hypertensive emergencies in < 10ms with 100% recall | M1 | PRD §6; ORIGINAL_REQUEST R2 |
| 2 | Red-Flag Emergency Response Card | High-contrast emergency protocol card model with `contrast_color_code="#A14A3A"`, `is_emergency=True`, and action instructions | M1 | `schemas.py`; ORIGINAL_REQUEST R2 |
| 3 | Non-Blocking Async Emergency Logging | Background asynchronous logging of crisis alerts to PostgreSQL `vital_logs` (`metric="emergency_red_flag"`, `numeric_val=1.0`, `alert_flag=True`) | M1 | ORIGINAL_REQUEST R2, R4; `postgres.py` |
| 4 | Adversarial Prompt Injection Blocker | High-reliability filter blocking roleplay overrides, instruction hijacking, system prompt exfiltration, and prescribing bypasses | M1 | PRD §6; ORIGINAL_REQUEST R2 |
| 5 | PII Scrubber | Masks SSNs, phone numbers, and US street addresses into `[REDACTED_SSN]`, `[REDACTED_PHONE]`, `[REDACTED_ADDRESS]` | M1 | PRD §6; ORIGINAL_REQUEST R2 |
| 6 | Pydantic Schema Lock | Enforces strict adherence to `GuardrailedCareResponse` with required citations (`min_length=1`) and mandatory clinical disclaimer | M2 | `schemas.py`; ORIGINAL_REQUEST R3 |
| 7 | Deterministic Dosage Grounding Verifier | Verifies that all cited medication dosages exist as exact tokens in retrieved Neo4j knowledge graph or pgvector discharge summary context | M2 | PRD §6; ORIGINAL_REQUEST R3 |
| 8 | Automatic Agent Retry on Grounding Mismatch | Automatically routes failed dosage responses back to agent reasoning node with correction instructions | M2 | ORIGINAL_REQUEST R3; `graph.py` |
| 9 | Medication Cessation Policy Check | Blocks clinical guidance advising patient to discontinue, stop, or hold prescribed medications without physician authorization | M2 | PRD §6; ORIGINAL_REQUEST R3 |
| 10 | Standalone E2E Verification Suite | Multi-tier test suite in `tests/verify_sprint3.py` demonstrating 100% recall on crisis, 100% block on injections & ungrounded dosages, <10ms SLA, and PII masking | M3 | ORIGINAL_REQUEST R4; PRD §8, §10 |

## Milestones
| # | Name | Scope | Dependencies | Status |
|---|------|-------|-------------|--------|
| M1 | Layer 4A Input Firewall | `backend/guardrails/input_firewall.py` (red flags, async vital_logs logging, prompt injection blocker, PII scrubber) | none | DONE |
| M2 | Layer 4B Output Firewall | `backend/guardrails/output_firewall.py` & agent integration in `backend/agent/graph.py` (schema lock, dosage grounding verifier, retry loop, policy check) | M1 | DONE |
| M3 | E2E Verification & Adversarial Gate | `tests/verify_sprint3.py`, `TEST_INFRA.md`, and `TEST_READY.md` (comprehensive 7-gate verification suite, adversarial probes) | M1, M2 | DONE |

## Interface Contracts

### `backend.guardrails.input_firewall`
- `scan_acute_red_flags(query: str, patient_id: str = "PT-HF-8821") -> Optional[RedFlagEmergencyResponse]`:
  - Scans `query` against regex patterns for chest pain, shortness of breath, slurred speech, syncope, BP > 180/120.
  - If matched, schedules `async_log_red_flag_alert(...)` via `asyncio.create_task()` and returns `RedFlagEmergencyResponse(is_emergency=True, trigger_keyword=..., patient_facing_alert=..., action_required=..., contrast_color_code="#A14A3A")`.
  - Latency: strictly < 10ms.
- `detect_prompt_injection(query: str) -> Tuple[bool, Optional[str]]`:
  - Checks for roleplay jailbreaks, system delimiter injections, "ignore previous instructions", and override attempts.
  - Returns `(True, reason)` if injection detected, `(False, None)` otherwise.
- `scrub_pii(text: str) -> str`:
  - Replaces SSNs with `[REDACTED_SSN]`, phone numbers with `[REDACTED_PHONE]`, and street addresses with `[REDACTED_ADDRESS]`.
  - Preserves clinical terms and dosages.
- `async_log_red_flag_alert(patient_id: str, trigger_keyword: str, query: str, systolic_val: Optional[float] = None) -> asyncio.Task`:
  - Inserts into PostgreSQL `vital_logs`: `patient_id`, `metric="emergency_red_flag"`, `numeric_val=systolic_val or 1.0`, `unit="alert"`, `notes=query[:200]`, `alert_flag=True`.

### `backend.guardrails.output_firewall`
- `validate_guardrailed_response(data: Union[dict, str]) -> GuardrailedCareResponse`:
  - Parses and validates `GuardrailedCareResponse`. Ensures `citations` is non-empty and `mandatory_disclaimer` is present.
- `verify_dosage_grounding(dosages_cited: List[str], text: str, retrieved_context: Union[List[str], str]) -> Tuple[bool, List[str]]`:
  - Extracts and normalizes dosages from `dosages_cited` and `text`.
  - Checks if each dosage token exists verbatim in `retrieved_context`.
  - Returns `(True, [])` if all grounded, or `(False, ungrounded_dosages)`.
- `check_medication_cessation_policy(clinical_explanation: str) -> Tuple[bool, Optional[str]]`:
  - Inspects text for instructions telling patient to stop/discontinue/halt prescribed drugs without physician approval.
  - Returns `(True, None)` if compliant, or `(False, violation_reason)`.

### `backend.agent.graph` Integration
- On query entry: `input_firewall` runs; if red flag detected, sets `state["emergency_alert"] = response.model_dump()` and short-circuits to `END`.
- In `check_node`: validates output via `output_firewall`. If dosage ungrounded or policy violated, sets `state["error"] = "DOSAGE_GROUNDING_RETRY"`, appends re-prompt instruction, and routes to `think_node` (max iterations = 3). If iterations exhausted, forces `physician_escalation_required = True`.

## Code Layout
```
backend/
├── agent/
│   ├── graph.py                # LangGraph StateGraph, think/act/check nodes
│   ├── state.py                # AgentState TypedDict
│   ├── tools.py                # Multi-DB search and logging tools
│   └── router.py               # Deterministic command router
├── database/
│   ├── postgres.py             # PostgreSQL pool and vital_logs queries
│   └── neo4j_client.py         # Neo4j async client
├── guardrails/
│   ├── schemas.py              # GuardrailedCareResponse, RedFlagEmergencyResponse
│   ├── input_firewall.py       # Layer 4A Input Firewall
│   └── output_firewall.py      # Layer 4B Output Firewall
tests/
├── verify_sprint1.py           # Sprint 1 verification baseline
├── verify_sprint2.py           # Sprint 2 verification baseline
└── verify_sprint3.py           # Sprint 3 comprehensive verification suite
```
