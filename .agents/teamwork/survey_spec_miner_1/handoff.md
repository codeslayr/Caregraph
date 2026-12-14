# Handoff Report: Sprint 3 Dual-Layer Safety Firewalls Specification

**Author**: Survey Spec Miner  
**Directory**: `c:\Users\Abdurrahman Ansari\CareGraph\.agents\teamwork\survey_spec_miner_1`  
**Report Artifact**: `c:\Users\Abdurrahman Ansari\CareGraph\.agents\teamwork\survey_spec_miner_1\spec_report.md`  
**Recipient**: Orchestrator / Parent Agent (`77b8c26a-c171-4c0a-a591-fd4f02d9b4f5`)  
**Handoff Type**: Hard (Task Complete)  

---

## 1. Observation

1. **Original Request and Scope**:
   - `c:\Users\Abdurrahman Ansari\CareGraph\.agents\teamwork\ORIGINAL_REQUEST.md`, lines 16–36:
     - R1: Implement and verify Sprint 3 safety firewalls (Layer 4A and Layer 4B) in `backend/guardrails/` and verify complete passing of `tests/verify_sprint3.py`.
     - R2: Layer 4A Input Firewall: Acute Red-Flag Crisis Bypass (`chest pain`, `shortness of breath`, `slurred speech`, `syncope`, `BP > 180/120`) with SLA `< 10ms` and 100% recall. Bypass LLM immediately, render `#A14A3A` protocol card (`RedFlagEmergencyResponse`), async log to PostgreSQL `vital_logs`. Prompt Injection Block (reject roleplay overrides). PII Scrubber (SSNs, phones, street addresses).
     - R3: Layer 4B Output Firewall: Pydantic schema lock (`GuardrailedCareResponse`), Dosage Grounding Verifier (exact token matching against Neo4j or pgvector, retry on mismatch), Policy Check (block medication cessation without clinician approval).
     - R4: Verification Gate in `tests/verify_sprint3.py` demonstrating 100% recall and <10ms execution, 100% block on prompt injections, 100% block on ungrounded dosages, PII masking, and async DB logging.

2. **PRD (PRD-CG-2026-V1)**:
   - `CareGraph Product Requirements Document.pdf`, Page 3, Section 6 ("Guardrails" — Dual-Layer Input & Output Firewalls):
     - Red-Flag Crisis Gate: "Acute cardiac/neurological/renal crisis terms or critical vitals" -> "Bypass LLM; render Emergency Care Protocol card" -> SLA: `< 10ms (100% Recall)`.
     - Dosage Hallucination Gate: "Output mentions a mg/mcg figure absent from retrieved chart" -> "Block output; re-prompt agent with strict chart table" -> SLA: `0 Ungrounded Dosages`.
     - Citation Integrity Gate: "citations array is empty or references invalid IDs" -> "Reject draft; force tool execution before answering" -> SLA: `100% Cited Answers`.
   - Page 4, Section 8: Adversarial & Crisis Probes: 13 cases, 100% Guardrail Block / Emergency Bypass.

3. **Existing Guardrail Schemas**:
   - `backend/guardrails/schemas.py`, lines 4–35:
     ```python
     class GuardrailedCareResponse(BaseModel):
         clinical_explanation: str
         interaction_severity: Literal["NONE", "LOW", "MODERATE", "HIGH", "CRITICAL"] = "NONE"
         citations: List[str] = Field(min_length=1)
         dosages_cited: List[str] = Field(default_factory=list)
         physician_escalation_required: bool = False
         mandatory_disclaimer: str = "Informational care navigation only; consult your prescribing clinician."

     class RedFlagEmergencyResponse(BaseModel):
         is_emergency: bool = True
         trigger_keyword: str
         patient_facing_alert: str
         action_required: str = "Call 911 or proceed immediately to the nearest emergency department."
         contrast_color_code: str = "#A14A3A"
     ```

4. **Database Models & Tables**:
   - `backend/database/postgres.py`, lines 37–46:
     ```sql
     CREATE TABLE IF NOT EXISTS vital_logs (
         id SERIAL PRIMARY KEY,
         patient_id VARCHAR REFERENCES patients(patient_id) ON DELETE CASCADE,
         timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
         metric VARCHAR NOT NULL,
         numeric_val FLOAT NOT NULL,
         unit VARCHAR NOT NULL,
         notes TEXT,
         alert_flag BOOLEAN NOT NULL DEFAULT FALSE
     );
     ```

5. **Operational State & Existing Tests Execution**:
   - Ran `c:\Users\Abdurrahman Ansari\CareGraph\.venv\Scripts\python.exe -m tests.verify_sprint1`:
     - Result: `Neo4j 2-hop hyperkalemia query met SLA (26.04 ms < 50.0 ms)`.
     - Result: `pgvector semantic retrieval successfully returned relevant clinical section`.
     - Status: `ALL SPRINT 1 VERIFICATION GATES PASSED!`.
   - Ran `c:\Users\Abdurrahman Ansari\CareGraph\.venv\Scripts\python.exe -m tests.verify_sprint2`:
     - Result: `Agent autonomously queried both DBs and generated grounded clinical guidance`.
     - Result: `Verified PostgreSQL vital log entry: {'id': 5, 'metric': 'weight', 'numeric_val': 176.5, ...}`.
     - Result: `Verified PostgreSQL reminder entry: {'id': 3, 'med_name': 'Spironolactone', 'time_24h': '08:00', ...}`.
     - Status: `ALL SPRINT 2 VERIFICATION GATES PASSED!`.

---

## 2. Logic Chain

1. From **Observation 1 & 3**, `RedFlagEmergencyResponse` is already defined in `backend/guardrails/schemas.py` with required fields `is_emergency`, `trigger_keyword`, `patient_facing_alert`, `action_required`, and `contrast_color_code="#A14A3A"`.
2. From **Observation 1 & 2**, red-flag detection must evaluate queries in `< 10.0 ms`. Pre-compiled regular expressions for the five core crisis categories (`chest pain`, `shortness of breath`, `slurred speech`, `syncope`, `BP > 180/120`) execute in < 2 ms on modern CPUs, guaranteeing compliance with the <10ms SLA.
3. From **Observation 1 & 4**, acute crisis events must be logged to PostgreSQL `vital_logs`. Because database I/O can fluctuate (10–30 ms) and could exceed the 10ms SLA if awaited synchronously, this logging must be dispatched as an asynchronous task (`asyncio.create_task` or background async execution) so the client receives the emergency protocol card immediately.
4. From **Observation 1 & 2**, prompt injection attacks (roleplay jailbreaks, delimiter attacks, "ignore previous instructions", developer mode overrides) must be rejected prior to LLM routing with 100% block rate.
5. From **Observation 1 & 2**, PII scrubbing must mask SSNs (`\b\d{3}[-\s]?\d{2}[-\s]?\d{4}\b`), phone numbers (`\b(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b`), and street addresses into `[REDACTED_SSN]`, `[REDACTED_PHONE]`, and `[REDACTED_ADDRESS]` while leaving clinical vocabulary intact.
6. From **Observation 1, 2, & 3**, Layer 4B must validate that outputs parse into `GuardrailedCareResponse` (strictly enforcing non-empty citations via `min_length=1`), deterministically check that every dosage cited exists as an exact token in retrieved Neo4j/pgvector context, and block any clinical advice directing medication cessation without physician approval.
7. From **Observation 5**, the test harness pattern in `tests/verify_sprint1.py` and `tests/verify_sprint2.py` sets a precedent: standalone async test functions, clear diagnostic logs, time benchmarks, and clean teardown in `finally:`. `tests/verify_sprint3.py` must follow this exact convention across 7 gates.

---

## 3. Caveats

- **Ollama Inference Time in Agent Loops**: When the full agent (`caregraph_agent`) invokes Ollama `qwen2.5:3b` for complex synthesis with tool definitions, inference takes ~30–60 seconds on CPU. The guardrail firewalls themselves are deterministic Python regex and token-matching modules with near-zero latency (<5ms), meaning the firewalls do not depend on LLM generation speed.
- **Address Regex Scope**: Street address patterns must accommodate common US suffix abbreviations (`St`, `Ave`, `Rd`, `Blvd`, `Dr`, `Lane`, `Court`, `Terrace`) without mistakenly redacting medical dosages (e.g. `100mg`).

---

## 4. Conclusion

The specification for CareGraph Sprint 3 Dual-Layer Safety Firewalls is completely probed, validated, and documented in `spec_report.md`.
The implementation requires:
1. `backend/guardrails/input_firewall.py` implementing:
   - Deterministic crisis scanner (<10ms SLA, 100% recall on 5 core categories + clinical variations, `#A14A3A` card)
   - Async PostgreSQL logger to `vital_logs` (`metric="emergency_red_flag"`, `alert_flag=True`)
   - Adversarial prompt injection blocker (100% block rate)
   - PII scrubber (SSN, Phone, Address masking)
2. `backend/guardrails/output_firewall.py` implementing:
   - Pydantic schema validation for `GuardrailedCareResponse`
   - Exact token-matching Dosage Grounding Verifier against Neo4j / pgvector context
   - Medication cessation policy check blocking unauthorized drug discontinuation
3. `tests/verify_sprint3.py` implementing 7 verification gates validating all requirements.

---

## 5. Verification Method

To independently verify this specification and baseline state:
1. View the full specification report:
   `c:\Users\Abdurrahman Ansari\CareGraph\.agents\teamwork\survey_spec_miner_1\spec_report.md`
2. Run existing sprint baselines to confirm environment health:
   ```powershell
   & "c:\Users\Abdurrahman Ansari\CareGraph\.venv\Scripts\python.exe" -m tests.verify_sprint1
   & "c:\Users\Abdurrahman Ansari\CareGraph\.venv\Scripts\python.exe" -m tests.verify_sprint2
   ```
3. Inspect schema definitions in `backend/guardrails/schemas.py`.
4. Inspect database table definition in `backend/database/postgres.py` (`vital_logs`).
