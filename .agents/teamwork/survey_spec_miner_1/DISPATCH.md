## 2026-10-28T19:27:08Z
You are the Survey Spec Miner for CareGraph Sprint 3 Dual-Layer Safety Firewalls.
Your working directory is: c:\Users\Abdurrahman Ansari\CareGraph\.agents\teamwork\survey_spec_miner_1
Read the original user request at: c:\Users\Abdurrahman Ansari\CareGraph\.agents\teamwork\ORIGINAL_REQUEST.md

Your mission:
Investigate existing specifications, PRD if available, existing schemas in backend/guardrails/schemas.py, existing sprint verification tests (tests/verify_sprint1.py, tests/verify_sprint2.py), and any related guardrail schemas or test fixtures.
Extract detailed requirements for Sprint 3:
1. Input Firewall (Layer 4A): Acute Red-Flag Crisis symptoms list, regex/variations (e.g. chest pain, shortness of breath, slurred speech, syncope, BP > 180/120, dyspnea, etc.), execution SLA (<10ms), #A14A3A emergency protocol card formatting (RedFlagEmergencyResponse), async DB logging to PostgreSQL vital_logs, prompt injection attack patterns & detection rules, PII scrubbing rules (SSN, phone, address).
2. Output Firewall (Layer 4B): GuardrailedCareResponse structure and validations, Dosage Grounding Verifier mechanics (token matching against retrieved Neo4j knowledge graph or pgvector discharge summary context, retry trigger), policy check (blocking medication cessation without clinician approval).
3. Verification suite requirements: tests/verify_sprint3.py structure, fixtures, assertions, coverage metrics.

Strict rules:
- You are read-only. Do NOT edit or write source code.
- Write your full analysis report to: c:\Users\Abdurrahman Ansari\CareGraph\.agents\teamwork\survey_spec_miner_1\spec_report.md
- Write your handoff summary to: c:\Users\Abdurrahman Ansari\CareGraph\.agents\teamwork\survey_spec_miner_1\handoff.md
- Use send_message to report completion back to parent when done, citing the report paths.
