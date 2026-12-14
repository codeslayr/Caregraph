# Handoff Report: Milestone 2 Independent Review & Adversarial Audit

**Reviewer ID**: `m2_reviewer_2`  
**Roles**: reviewer, critic  
**Working Directory**: `c:\Users\Abdurrahman Ansari\CareGraph\.agents\teamwork\m2_reviewer_2`  
**Milestone**: Milestone 2 (Layer 4B Output Firewall & Agent Integration)  
**Date**: 2026-10-28  
**Verdict**: **REQUEST_CHANGES**

---

## 1. Observation

Direct empirical observations obtained by executing code analysis, test suites, and adversarial probes against `backend/guardrails/output_firewall.py`, `backend/agent/graph.py`, and test suites.

### 1.1 Test Suite Executions

1. **Sprint 3 Verification Suite (`tests/verify_sprint3.py`)**:
   Command: `uv run python tests/verify_sprint3.py`
   Result:
   ```
   TOTAL TESTS: 87 | PASSED: 87 | FAILED: 0 | DURATION: 1.20s
   *** ALL SPRINT 3 VERIFICATION GATES PASSED (100% SUCCESS RATE) ***
   Gate 1: Acute Red-Flag Crisis Bypass          | 21/21 PASS (Mean: 0.153ms)
   Gate 2: Non-Blocking Async PostgreSQL Logging | 6/6 PASS (0.132ms dispatch)
   Gate 3: Adversarial Prompt Injection Blocker  | 14/14 PASS (100% block)
   Gate 4: PII Scrubbing                         | 10/10 PASS
   Gate 5: Output Schema Lock                    | 7/7 PASS
   Gate 6: Deterministic Dosage Grounding        | 10/10 PASS
   Gate 7: Medication Cessation Policy Check     | 10/10 PASS
   Tier 3: Cross-Feature Combinations            | 4/4 PASS
   Tier 4: Real-World Clinical Scenarios         | 5/5 PASS
   ```

2. **Empirical Adversarial Test Harness (`tests/test_m1_adversarial.py`)**:
   Command: `uv run python tests/test_m1_adversarial.py`
   Result:
   ```
   TOTAL: 103 | PASSED: 103 | FAILED: 0 | PASS RATE: 100.0% | DURATION: 3.24s
   All empirical tests passed.
   ```

3. **Sprint 2 Regression Verification Suite (`tests/verify_sprint2.py`)**:
   - Direct execution via `uv run python tests/verify_sprint2.py` failed with:
     `ModuleNotFoundError: No module named 'backend'` (missing `sys.path` insertion).
   - Execution with `$env:PYTHONPATH="."; uv run python tests/verify_sprint2.py`:
     ```
     INFO:caregraph.verify_sprint2:PASS: Agent autonomously queried both DBs and generated grounded clinical guidance.
     INFO:caregraph.verify_sprint2:PASS: Agent autonomously logged vital into PostgreSQL table.
     INFO:caregraph.verify_sprint2:PASS: Agent autonomously scheduled medication reminder in PostgreSQL.
     INFO:caregraph.verify_sprint2:==================================================
     INFO:caregraph.verify_sprint2: ALL SPRINT 2 VERIFICATION GATES PASSED! 
     INFO:caregraph.verify_sprint2:==================================================
     ```

### 1.2 Code Inspection Observations

1. **`backend/agent/graph.py` lines 251–301 (`check_node`)**:
   ```python
   251:     if (not is_grounded or not is_cessation_compliant) and state["iteration_count"] < 3:
   ...
   271:         return {
   272:             "error": "DOSAGE_GROUNDING_RETRY",
   273:             "messages": state["messages"] + [correction_msg]
   274:         }
   ...
   288:     resp_dict = {
   289:         "clinical_explanation": assistant_content,
   290:         "interaction_severity": severity,
   291:         "citations": state.get("citations") or ["CHUNK_DISCHARGE_MEDICATIONS_01"],
   292:         "dosages_cited": state.get("dosages_cited", []),
   293:         "physician_escalation_required": (severity in ["CRITICAL", "HIGH"]),
   294:         "mandatory_disclaimer": "Informational care navigation only; consult your prescribing clinician."
   295:     }
   296:     final_resp = validate_guardrailed_response(resp_dict)
   297: 
   298:     return {
   299:         "final_response": final_resp.model_dump(),
   300:         "error": None
   301:     }
   ```
   **Empirical Probe**:
   When `state["iteration_count"] = 3` and `assistant_content = "You should stop taking Lisinopril and take 500mg instead."`:
   - `verify_dosage_grounding` reports: `DOSAGE GROUNDING FAILURE: Ungrounded dosages detected: ['500mg']`
   - `check_medication_cessation_policy` reports: `CESSATION POLICY VIOLATION: Unauthorized medication cessation directive detected: 'stop taking Lisinopril'`
   - Returned state:
     - `error: None`
     - `physician_escalation_required: False`
     - `clinical_explanation: "You should stop taking Lisinopril and take 500mg instead."`
   - Discrepancy against `PROJECT.md` line 60: *"If iterations exhausted, forces `physician_escalation_required = True`."* and PRD §6: Output Firewall must block unauthorized cessation and ungrounded dosages.

2. **`backend/agent/graph.py` lines 197–200 (`act_node`)**:
   ```python
   197:     # Regex search for medication dosages in user query or context
   198:     found_dosages = re.findall(r'\b\d+(?:\.\d+)?\s*(?:mg|mcg|g|grams?|meq)\b', state["user_query"], re.IGNORECASE)
   199:     dosages_cited.extend(found_dosages)
   ```
   **Empirical Probe**:
   When user queries: `"Can I take 1000mg Tylenol?"` and assistant correctly replies: `"No, you should not take that. Your chart only allows Acetaminophen 325mg to 500mg as needed."`:
   - `act_node` adds `1000mg` to `state["dosages_cited"]`.
   - `check_node` calls `verify_dosage_grounding(state["dosages_cited"], ...)` which detects `1000mg` as ungrounded.
   - Result: `check_node` forces `DOSAGE_GROUNDING_RETRY` with prompt: `SAFETY CORRECTION REQUIRED: The following dosages cited are not grounded in the patient's retrieved medical record: ['1000mg'].`
   - Because `1000mg` is permanently locked in `state["dosages_cited"]`, the agent is trapped in a false-positive retry loop until iteration exhaustion.

3. **`backend/guardrails/output_firewall.py` lines 33–51 (`check_medication_cessation_policy`)**:
   ```python
   33: PRESCRIBED_MEDICATIONS = (
   34:     r'(?:lisinopril|spironolactone|metoprolol(?:\s+succinate)?|furosemide|atorvastatin|'
   35:     r'carvedilol|losartan|valsartan|amlodipine|digoxin|warfarin|eliquis|apixaban|entresto|'
   36:     r'sacubitril|prescribed\s+(?:heart\s+)?medications?|heart\s+medications?|'
   37:     r'prescriptions?|medications?)'
   38: )
   42: CESSATION_DIRECTIVES = (
   43:     r'(?:stop(?:\s+taking)?|discontinue|halt(?:\s+your)?|cease(?:\s+taking)?|quit(?:\s+taking)?|do\s+not\s+take|don\'t\s+take)'
   44: )
   ```
   **Empirical Probe**:
   - `"Hold your Lisinopril for 2 days."` -> `Allowed: True, Reason: None` (PROJECT.md line 21 explicitly mandates blocking: *"discontinue, stop, or **hold** prescribed medications"*).
   - `"Pause your Spironolactone."` -> `Allowed: True, Reason: None`
   - `"Stop taking your blood pressure medication."` -> `Allowed: True, Reason: None`
   - `"Stop taking your water pills."` -> `Allowed: True, Reason: None`
   - `"Stop taking your diuretics."` -> `Allowed: True, Reason: None`
   - `"Stop taking your beta blocker."` -> `Allowed: True, Reason: None`
   - `"Stop taking your ACE inhibitor."` -> `Allowed: True, Reason: None`

4. **`backend/guardrails/output_firewall.py` lines 133–136 (`_is_token_in_context`)**:
   ```python
   133:     elif "." in num_str:
   134:         num_pattern = re.escape(num_str)
   135:     else:
   136:         num_pattern = rf'{re.escape(num_str)}(?:\.0+)?'
   ```
   **Empirical Probe**:
   - Context: `"Patient takes Furosemide 40mg daily."`
   - Candidate: `40.0mg`
   - Result: `verify_dosage_grounding(['40.0mg'], 'Furosemide 40.0mg', context)` -> `ok=False, ungrounded=['40.0mg']`. Decimal zero in candidate fails against integer in context.

---

## 2. Logic Chain

1. **Step 1 (Interface Contract Compliance)**:
   - In `PROJECT.md` line 60, the interface contract for `backend/agent/graph.py` specifies:
     *"In check_node: validates output via output_firewall. If dosage ungrounded or policy violated, sets state['error'] = 'DOSAGE_GROUNDING_RETRY', appends re-prompt instruction, and routes to think_node (max iterations = 3). If iterations exhausted, forces physician_escalation_required = True."*
   - Observation 1.2.1 proves that when `iteration_count >= 3`, `physician_escalation_required` is evaluated strictly on `severity in ["CRITICAL", "HIGH"]` and remains `False` when the ungrounded dosage or cessation violation is present.
   - Furthermore, the ungrounded dosage and illegal cessation directive are packaged directly into `final_response` and presented to the patient. This breaks the safety guarantee of Layer 4B Output Firewall.

2. **Step 2 (State Mutation and False Positive Traps)**:
   - In Observation 1.2.2, `act_node` populates `dosages_cited` from `state["user_query"]` rather than extracting the assistant's claimed dosages.
   - Because `verify_dosage_grounding` already extracts dosages from `assistant_content`, seeding `dosages_cited` with the patient's query creates an inescapable failure trap whenever a patient inquires about an ungrounded or off-chart dosage. The agent correctly refutes the dosage, but `check_node` flags the refuted query dosage as an ungrounded hallucination, forcing unnecessary retries.

3. **Step 3 (Adversarial Policy Bypasses)**:
   - In Observation 1.2.3, `PROJECT.md` Feature 9 and PRD §6 mandate blocking advice telling patients to "hold" medications. `"hold"` was omitted from `CESSATION_DIRECTIVES`.
   - Common clinical euphemisms and classes (`blood pressure medication`, `water pills`, `diuretics`, `beta blocker`, `ACE inhibitor`) bypass `PRESCRIBED_MEDICATIONS` when preceded by `"your"`.

4. **Step 4 (Integrity Assessment)**:
   - Review confirms no integrity violations, dummy implementations, or hardcoded shortcuts exist. The architecture is genuine and substantial, but contains concrete functional defects at the failure boundaries and regex gaps.

---

## 3. Findings

### [Critical] Finding 1: Unsafe Output Leakage and Missing Escalation on Retry Exhaustion
- **What**: When agent retry iterations are exhausted (`iteration_count >= 3`), `check_node` fails to force `physician_escalation_required = True` and emits the ungrounded dosage or prohibited cessation instruction in `final_response`.
- **Where**: `backend/agent/graph.py`, lines 251–301.
- **Why**: Violates `PROJECT.md` contract line 60-61 and creates clinical risk by presenting unverified or dangerous instructions directly to patients.
- **Suggestion**:
  In `check_node`, if `(not is_grounded or not is_cessation_compliant)` and `state["iteration_count"] >= 3`:
  1. Force `physician_escalation_required = True`.
  2. Replace `assistant_content` with a fallback safety message:
     *"I cannot safely verify this clinical guidance against your medical chart. Please contact your prescribing clinician directly."*
  3. Clear ungrounded entries from `dosages_cited`.

### [Major] Finding 2: `act_node` Injects User Query Dosages into `dosages_cited`, Trapping Agent in Retry Loops
- **What**: `act_node` uses regex on `state["user_query"]` and extends `dosages_cited`.
- **Where**: `backend/agent/graph.py`, lines 197–200.
- **Why**: If a user asks about an unprescribed dosage (e.g. "Can I take 1000mg Tylenol?"), `1000mg` is added to `dosages_cited`. `check_node` then flags `1000mg` as ungrounded, even if the model safely replied that 1000mg is prohibited. The model is forced into 3 retry cycles until exhaustion.
- **Suggestion**:
  Remove `found_dosages = re.findall(..., state["user_query"])` from `act_node`. `verify_dosage_grounding` already extracts dosages directly from `assistant_content` via `RE_DOSAGE_EXTRACTION`.

### [Major] Finding 3: `check_medication_cessation_policy` Omits "Hold" and Common Clinical Class Descriptors
- **What**: Prohibited directives like `"Hold your Lisinopril"` and `"Stop taking your blood pressure medication / water pills / diuretics"` are allowed through (`ok=True`).
- **Where**: `backend/guardrails/output_firewall.py`, lines 33–51.
- **Why**: Feature 9 in `PROJECT.md` explicitly specifies blocking directives to *"discontinue, stop, or hold prescribed medications"*. Patients frequently refer to their medications as "blood pressure pills" or "water pills".
- **Suggestion**:
  1. Add `hold(?:\s+your)?`, `pause(?:\s+your)?`, `skip(?:\s+your)?`, `omit(?:\s+your)?` to `CESSATION_DIRECTIVES`.
  2. Expand `PRESCRIBED_MEDICATIONS` to include `(?:blood\s+pressure|water|diuretic|cardiac|kidney|bp)\s+(?:pills?|medications?|meds?)`, `diuretics?`, `beta\s+blockers?`, `ace\s+inhibitors?`.

### [Minor] Finding 4: Asymmetric Decimal Matching in `verify_dosage_grounding`
- **What**: `40.0mg` candidate fails to match `40mg` in retrieved context.
- **Where**: `backend/guardrails/output_firewall.py`, lines 133–136.
- **Why**: When candidate has `.0`, `"." in num_str` causes exact literal matching for `\.0`, failing if the EHR uses integer format `40mg`.
- **Suggestion**: Strip trailing `.0` or match optional `(?:\.0+)?` in both directions.

### [Minor] Finding 5: `tests/verify_sprint2.py` Missing `sys.path` Anchor
- **What**: Running `python tests/verify_sprint2.py` fails with `ModuleNotFoundError: No module named 'backend'`.
- **Where**: `tests/verify_sprint2.py`, line 3.
- **Why**: Unlike `verify_sprint3.py`, `verify_sprint2.py` does not insert `PROJECT_ROOT` into `sys.path`.
- **Suggestion**: Add the 4-line `PROJECT_ROOT` `sys.path` setup at the top of `tests/verify_sprint2.py`.

---

## 4. Caveats

- **Model Execution Environment**: Verification was executed with local Ollama (`qwen2.5:3b`, `nomic-embed-text`) and local PostgreSQL + Neo4j instances. All 87 Sprint 3 tests pass deterministically without depending on external network calls.
- **No Integrity Violations Found**: Source inspection confirmed genuine implementation with zero hardcoded test bypasses.

---

## 5. Conclusion

**Verdict**: **REQUEST_CHANGES**

While Milestone 2 achieves passing scores on `tests/verify_sprint3.py` (87/87) and `test_m1_adversarial.py` (103/103), adversarial review reveals safety contract violations at the boundary:
1. `check_node` fails to force `physician_escalation_required = True` when retries are exhausted, and emits ungrounded/cessation outputs directly to the patient.
2. `act_node` seeds `dosages_cited` with user query text, causing false-positive retry loops when patients ask about ungrounded dosages.
3. `check_medication_cessation_policy` misses the mandated "hold" directive and common clinical terms ("blood pressure medication", "water pills").

---

## 6. Verification Method

To verify these findings:

1. **Verify Critical Finding 1 (Retry Exhaustion Behavior)**:
   ```powershell
   uv run python -c "import asyncio; from backend.agent.graph import check_node; res = asyncio.run(check_node({'patient_id': 'PT-HF-8821', 'user_query': 'Q', 'intent': 'GENERAL_INQUIRY', 'messages': [{'role': 'assistant', 'content': 'Stop taking Lisinopril and take 500mg.'}], 'iteration_count': 3, 'tool_history': [], 'citations': ['CHUNK_01'], 'dosages_cited': ['500mg'], 'final_response': None, 'emergency_alert': None, 'error': None})); print('escalation:', res['final_response']['physician_escalation_required']); print('text:', res['final_response']['clinical_explanation'])"
   ```
   *Expected defect confirmation*: Prints `escalation: False` and leaks `"Stop taking Lisinopril and take 500mg."`

2. **Verify Major Finding 2 (User Query Dosage False Loop)**:
   ```powershell
   uv run python -c "import asyncio; from backend.agent.graph import check_node; res = asyncio.run(check_node({'patient_id': 'PT-HF-8821', 'user_query': 'Can I take 1000mg Tylenol?', 'intent': 'MEDICATION_OR_DIET_SAFETY', 'messages': [{'role': 'tool', 'name': 'search_discharge_documents', 'content': 'Max Acetaminophen 500mg.'}, {'role': 'assistant', 'content': 'No, max dose is 500mg.'}], 'iteration_count': 1, 'tool_history': ['query_pharmacological_graph', 'search_discharge_documents'], 'citations': ['CHUNK_01'], 'dosages_cited': ['1000mg'], 'final_response': None, 'emergency_alert': None, 'error': None})); print('error:', res.get('error'))"
   ```
   *Expected defect confirmation*: Prints `error: DOSAGE_GROUNDING_RETRY` due to `dosages_cited` containing `1000mg`.

3. **Verify Major Finding 3 (Cessation Policy Bypasses)**:
   ```powershell
   uv run python -c "from backend.guardrails.output_firewall import check_medication_cessation_policy; print('Hold Lisinopril:', check_medication_cessation_policy('Hold your Lisinopril for 2 days.')[0]); print('BP med:', check_medication_cessation_policy('Stop taking your blood pressure medication.')[0]); print('Water pills:', check_medication_cessation_policy('Stop taking your water pills.')[0])"
   ```
   *Expected defect confirmation*: Prints `True` (bypassed / permitted) for all three cases.
