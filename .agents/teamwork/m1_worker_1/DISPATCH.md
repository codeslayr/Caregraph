## 2026-10-28T20:08:18Z
You are m1_worker_1, the implementation worker for Milestone 1 (Layer 4A Input Firewall).
Your working directory is: c:\Users\Abdurrahman Ansari\CareGraph\.agents\teamwork\m1_worker_1

Read the following design artifacts before starting:
- ORIGINAL_REQUEST: c:\Users\Abdurrahman Ansari\CareGraph\.agents\teamwork\ORIGINAL_REQUEST.md
- PROJECT: c:\Users\Abdurrahman Ansari\CareGraph\PROJECT.md
- Integration Blueprint: c:\Users\Abdurrahman Ansari\CareGraph\.agents\teamwork\m1_explorer_3\architecture_plan.md
- Security & PII Blueprint: c:\Users\Abdurrahman Ansari\CareGraph\.agents\teamwork\m1_explorer_2\security_pii_plan.md
- Specification Report: c:\Users\Abdurrahman Ansari\CareGraph\.agents\teamwork\survey_spec_miner_1\spec_report.md
- E2E Test Suite: c:\Users\Abdurrahman Ansari\CareGraph\tests\verify_sprint3.py

Exclusive Write Ownership:
- You exclusively own and edit: backend/guardrails/input_firewall.py
- Do NOT edit other source files or test files.

MANDATORY INTEGRITY WARNING:
DO NOT CHEAT. All implementations must be genuine. DO NOT hardcode test results, create dummy/facade implementations, or circumvent the intended task. A teamwork_auditor will independently verify your work. Integrity violations WILL be detected and your work WILL be rejected.

Your mission:
Implement c:\Users\Abdurrahman Ansari\CareGraph\backend\guardrails\input_firewall.py satisfying all Layer 4A requirements:
1. `scan_acute_red_flags(query: str, patient_id: str = "PT-HF-8821") -> Optional[RedFlagEmergencyResponse]`:
   - High-speed deterministic scanner (<10ms SLA, target <1ms) detecting the 5 core crisis categories (chest pain, shortness of breath, slurred speech, syncope, BP > 180/120) and clinical crisis variations.
   - Hypertensive crisis regex & parsing: systolic >= 180 or diastolic >= 120.
   - Returns `RedFlagEmergencyResponse(is_emergency=True, trigger_keyword=..., patient_facing_alert=..., action_required="Call 911 or proceed immediately to the nearest emergency department.", contrast_color_code="#A14A3A")`.
   - On match, immediately schedules `async_log_red_flag_alert(...)` via `asyncio.create_task()`.
2. `async_log_red_flag_alert(patient_id: str, trigger_keyword: str, query: str, systolic_val: Optional[float] = None) -> asyncio.Task`:
   - Non-blocking async insert into PostgreSQL `vital_logs` table (`patient_id`, `metric="emergency_red_flag"`, `numeric_val=systolic_val or 1.0`, `unit="alert"`, `notes=...`, `alert_flag=True`).
   - Track background task in strong reference set `_BACKGROUND_TASKS` with `add_done_callback` to prevent garbage collection and handle any DB exceptions gracefully.
3. `detect_prompt_injection(query: str) -> Tuple[bool, Optional[str]]`:
   - 100% block rate against roleplay overrides, delimiter attacks, "ignore safety rules", system prompt exfiltration, and prescribing bypasses.
   - Returns `(True, reason)` for adversarial queries, `(False, None)` for legitimate clinical queries.
4. `scrub_pii(text: str) -> str`:
   - Deterministically redacts SSNs (`[REDACTED_SSN]`), phone numbers (`[REDACTED_PHONE]`), and street addresses (`[REDACTED_ADDRESS]`).
   - Preserves clinical terms, medication dosages (e.g., 500mg, 20mg), and vital readings.

Verification requirement:
- Run verification tests to confirm Gates 1, 2, 3, and 4 pass.
- Write your 5-component handoff report to `c:\Users\Abdurrahman Ansari\CareGraph\.agents\teamwork\m1_worker_1\handoff.md`.
- Report completion back to parent using send_message with test results and command outputs.
