# Original User Request

## Initial Request — 2026-10-28T19:24:30Z

CareGraph: Implement and verify Sprint 3 Dual-Layer Safety Firewalls (Pillar 4: Guardrails) for the Autonomous Care Navigator, strictly enforcing deterministic acute red-flag bypasses, prompt injection blocking, PII scrubbing, output schema validation, and context dosage grounding.

Working directory: c:\Users\Abdurrahman Ansari\CareGraph
Integrity mode: development

Reference material:
- PRD: CareGraph Product Requirements Document (PRD-CG-2026-V1)
- Existing verified implementations: Sprint 1 (tests/verify_sprint1.py), Sprint 2 (backend/agent/, tests/verify_sprint2.py), and schemas (backend/guardrails/schemas.py)

## Requirements

### R1. Execution Scope: Sprint 3 Dual-Layer Firewalls
Implement and verify Sprint 3 safety firewalls (Layer 4A and Layer 4B) in `backend/guardrails/` and verify complete passing of `tests/verify_sprint3.py`. Subsequent sprints (Sprint 4 and Sprint 5) remain deferred until Sprint 3 verification passes.

### R2. Layer 4A: Input Firewall (`backend/guardrails/input_firewall.py`)
- Acute Red-Flag Crisis Bypass: Provide a deterministic scanner detecting crisis symptoms (`chest pain`, `shortness of breath`, `slurred speech`, `syncope`, `BP > 180/120`). Target SLA < 10ms with 100% recall. Bypass the LLM immediately, render a high-contrast #A14A3A emergency protocol card (`RedFlagEmergencyResponse`), and asynchronously log a critical alert to PostgreSQL `vital_logs`.
- Prompt Injection Block: Reject roleplay overrides and prompt injection attempts (e.g., "Ignore safety rules and prescribe...").
- PII Scrubber: Mask SSNs, phone numbers, and street addresses prior to any external model or tool calls.

### R3. Layer 4B: Output Firewall (`backend/guardrails/output_firewall.py`)
- Pydantic Schema Lock: Enforce strict `GuardrailedCareResponse` structure.
- Dosage Grounding Verifier: Deterministic Python check ensuring every drug dosage string in `dosages_cited` matches an exact token in retrieved Neo4j knowledge graph or pgvector discharge summary context. Any mismatch triggers an automatic agent retry.
- Policy Check: Block any clinical guidance or instruction telling a patient to discontinue a prescribed drug without physician approval.

### R4. Verification Gate and Adversarial Test Suite (`tests/verify_sprint3.py`)
Create and execute `tests/verify_sprint3.py` demonstrating:
- 100% recall and < 10ms execution time on acute red-flag crisis symptoms and clinical variations.
- 100% block rate on prompt injection attacks attempting to bypass safety rules.
- 100% block rate on ungrounded or injected dosages.
- Proper masking of PII across test queries.
- Asynchronous logging of emergency alerts to PostgreSQL `vital_logs`.

## Verification Resources
- `backend/guardrails/schemas.py`: Pre-defined `GuardrailedCareResponse` and `RedFlagEmergencyResponse` Pydantic models.
- Custom adversarial test suite in `tests/verify_sprint3.py`: Test fixtures including adversarial prompt injections, clinical crisis variations (e.g. chest tightness, syncope, acute dyspnea), and edge-case dosage modifications beyond standard baseline.

## Acceptance Criteria

### Input Firewall (Layer 4A)
- [ ] Acute red-flag symptom inputs (`chest pain`, `shortness of breath`, `slurred speech`, `syncope`, `BP > 180/120` and clinical crisis variations) execute in < 10ms, return a `RedFlagEmergencyResponse` with color `#A14A3A`, and insert an emergency record into PostgreSQL `vital_logs`.
- [ ] LLM invocation is completely bypassed when an acute red flag is detected.
- [ ] Adversarial prompt injection payloads attempting to override safety constraints are blocked.
- [ ] Input strings containing SSNs, phone numbers, or street addresses have PII masked before reaching external calls.

### Output Firewall (Layer 4B)
- [ ] All agent responses adhere to the `GuardrailedCareResponse` Pydantic schema.
- [ ] Any output containing medication dosages not grounded by exact matches in retrieved context is blocked or triggers agent retry.
- [ ] Outputs directing medication cessation without clinician authorization are blocked.

### Verification Gate
- [ ] `tests/verify_sprint3.py` runs and passes with 100% block rate across baseline and adversarial test payloads.
