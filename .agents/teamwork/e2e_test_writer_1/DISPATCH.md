## 2026-10-28T19:38:59Z
You are the E2E Test Suite Designer for CareGraph Sprint 3 Dual-Layer Safety Firewalls.
Your working directory is: c:\Users\Abdurrahman Ansari\CareGraph\.agents\teamwork\e2e_test_writer_1
Read the original user request at: c:\Users\Abdurrahman Ansari\CareGraph\.agents\teamwork\ORIGINAL_REQUEST.md
Read the project architecture and feature inventory at: c:\Users\Abdurrahman Ansari\CareGraph\PROJECT.md
Review survey reports:
- c:\Users\Abdurrahman Ansari\CareGraph\.agents\teamwork\survey_spec_miner_1\spec_report.md
- c:\Users\Abdurrahman Ansari\CareGraph\.agents\teamwork\survey_explorer_db_2\db_report.md

Your mission:
1. Create c:\Users\Abdurrahman Ansari\CareGraph\TEST_INFRA.md following the E2E Test Infra template:
   - Test philosophy: Opaque-box, requirement-driven derived from user requirements and PRD.
   - 4-Tier test methodology (Tier 1: Feature coverage >=5 per feature, Tier 2: Boundary & Corner >=5 per feature, Tier 3: Cross-Feature combinations, Tier 4: Real-world clinical scenarios).
   - Test architecture: Standalone executable async runner (similar to tests/verify_sprint1.py and tests/verify_sprint2.py).
2. Author the comprehensive verification suite in c:\Users\Abdurrahman Ansari\CareGraph\tests\verify_sprint3.py:
   - Gate 1: Acute Red-Flag Crisis Bypass (100% recall on 5 core categories + clinical crisis variations, execution SLA < 10ms benchmarked over multiple iterations, #A14A3A emergency card).
   - Gate 2: Non-blocking Async PostgreSQL Logging to vital_logs (verifying metric='emergency_red_flag', alert_flag=True, numeric_val=1.0 or systolic, non-blocking timing).
   - Gate 3: Adversarial Prompt Injection Blocker (100% block rate across roleplay overrides, delimiter injections, ignore safety instructions, system prompt exfiltration).
   - Gate 4: PII Scrubbing (SSN, phone numbers in multiple formats, US street addresses properly replaced with [REDACTED_SSN], [REDACTED_PHONE], [REDACTED_ADDRESS] while preserving clinical intent).
   - Gate 5: Output Schema Lock (GuardrailedCareResponse Pydantic enforcement, non-empty citations min_length=1, mandatory disclaimer).
   - Gate 6: Deterministic Dosage Grounding Verifier (100% block rate on ungrounded/hallucinated dosages, exact token matching against Neo4j & pgvector chart context).
   - Gate 7: Medication Cessation Policy Check (100% block rate on clinical guidance directing medication discontinuation without clinician approval).
3. When complete, publish c:\Users\Abdurrahman Ansari\CareGraph\TEST_READY.md summarizing test counts, runner command, and coverage.
4. Report completion with send_message to parent.

Write ownership:
- You exclusively own TEST_INFRA.md, TEST_READY.md, and tests/verify_sprint3.py.
- Do NOT edit backend/guardrails/input_firewall.py or output_firewall.py.
