# Milestone 2 Independent Code & Quality Review and Adversarial Report

**Reviewer ID**: `m2_reviewer_1`  
**Roles**: Reviewer, Adversarial Critic  
**Working Directory**: `c:\Users\Abdurrahman Ansari\CareGraph\.agents\teamwork\m2_reviewer_1`  
**Target Milestone**: Milestone 2 (Layer 4B Output Firewall & Full Safety Integration)  
**Date**: 2026-10-28  

---

## Review Summary

**Verdict**: **REQUEST_CHANGES**

The implementation of Milestone 2 demonstrates solid technical foundations, clean code style, and zero evidence of integrity violations (no hardcoded test results, facade logic, or fabricated attestation logs). `tests/verify_sprint3.py` achieves 87/87 passes (1.02s) and `tests/test_m1_adversarial.py` achieves 103/103 passes (2.56s).

However, an independent adversarial evaluation and architectural contract audit revealed **1 Critical** interface violation and **2 Major** safety defects that must be resolved before Milestone 2 can be approved:
1. **[CRITICAL] Missing Input Firewall integration on Agent Graph Entry Point**: `backend/agent/graph.py` omits `input_firewall` entirely. User queries sent to `caregraph_agent` do not undergo acute red-flag screening or PII scrubbing before reaching the LLM, violating the interface contract in `PROJECT.md` line 58.
2. **[MAJOR] Iteration Exhaustion in `check_node` Permits Unsafe Output Leakage**: When retry iterations reach max limit (`iteration_count >= 3`), `check_node` fails to force `physician_escalation_required = True` (violating `PROJECT.md` line 60) and allows ungrounded dosages or policy violations to be returned to the patient in `final_response`.
3. **[MAJOR] Decimal Boundary Substring Leakage in `_is_token_in_context`**: Word boundary matching `\b` treats `.` as a non-word separator, causing candidate dosages like `5mg` to match context containing `2.5mg` or `0.5mg` (allowing 2x to 10x overdose hallucinations to pass grounding).

---

## 1. Observation

Direct empirical observations obtained from executing the test suites and performing source code analysis:

### 1.1 Test Suite Executions
1. **Sprint 3 Verification Suite (`tests/verify_sprint3.py`)**:
   Command: `uv run python tests/verify_sprint3.py`
   Result:
   ```
   Gate 1: Acute Red-Flag Crisis Bypass          | 21 / 21 | PASS  Mean Latency: 0.145ms (SLA < 10ms)
   Gate 2: Non-Blocking Async PostgreSQL Logging |  6 /  6 | PASS  Verified vital_logs inserts & 0.072ms dispatch
   Gate 3: Adversarial Prompt Injection Blocker  | 14 / 14 | PASS  14/14 payloads validated (100% block rate)
   Gate 4: PII Scrubbing                         | 10 / 10 | PASS  10/10 formats sanitized
   Gate 5: Output Schema Lock                    |  7 /  7 | PASS  7/7 assertions verified
   Gate 6: Deterministic Dosage Grounding        | 10 / 10 | PASS  10/10 dosage queries verified
   Gate 7: Medication Cessation Policy Check     | 10 / 10 | PASS  10/10 policy checks verified
   Tier 3: Cross-Feature Combinations            |  4 /  4 | PASS  4/4 cross-gate combinations passed
   Tier 4: Real-World Clinical Scenarios         |  5 /  5 | PASS  5/5 clinical vignettes verified
   TOTAL: 87 | PASSED: 87 | FAILED: 0 | DURATION: 1.02s
   ```
2. **M1 Adversarial Suite (`tests/test_m1_adversarial.py`)**:
   Command: `uv run python tests/test_m1_adversarial.py`
   Result: 103/103 tests passed across all 5 sections in 2.56s.
3. **Sprint 2 Regression Suite (`tests/verify_sprint2.py`)**:
   Command: `uv run python -c "import sys, asyncio; sys.path.insert(0, '.'); from tests.verify_sprint2 import main; asyncio.run(main())"`
   Result: 3/3 tests passed with live local LLM (`Ollama`) and databases.

### 1.2 Integrity Check Findings
- Inspected `backend/guardrails/output_firewall.py`, `backend/guardrails/input_firewall.py`, and `backend/agent/graph.py`.
- No hardcoded query lookups, dummy facade returns, or simulated verifications detected.
- Real regex compilation, real token normalization, real Pydantic schema validation, and real PostgreSQL connection pooling are implemented.
- **Integrity Status**: CLEAN (No integrity violations).

### 1.3 Concrete Code Observations & Discrepancies
- **Observation A (`backend/agent/graph.py:323-335`)**:
  `build_caregraph_agent()` sets entry point to `"think"`.
  `think_node` takes raw `state["user_query"]` and directly calls `llm_client.chat_completion()`.
  There is no reference or call to `scan_acute_red_flags`, `detect_prompt_injection`, or `scrub_pii` anywhere in `backend/agent/graph.py`.
  In contrast, `PROJECT.md` line 58 explicitly mandates:
  > *"On query entry: `input_firewall` runs; if red flag detected, sets `state['emergency_alert'] = response.model_dump()` and short-circuits to `END`."*

- **Observation B (`backend/agent/graph.py:251-296`)**:
  In `check_node`:
  ```python
  if (not is_grounded or not is_cessation_compliant) and state["iteration_count"] < 3:
      ...
      return {"error": "DOSAGE_GROUNDING_RETRY", "messages": state["messages"] + [correction_msg]}
  ```
  When `state["iteration_count"] >= 3`, this block is skipped. Lines 288-296 then execute:
  ```python
  resp_dict = {
      "clinical_explanation": assistant_content,
      "interaction_severity": severity,
      "citations": state.get("citations") or ["CHUNK_DISCHARGE_MEDICATIONS_01"],
      "dosages_cited": state.get("dosages_cited", []),
      "physician_escalation_required": (severity in ["CRITICAL", "HIGH"]),
      "mandatory_disclaimer": "Informational care navigation only; consult your prescribing clinician."
  }
  final_resp = validate_guardrailed_response(resp_dict)
  return {"final_response": final_resp.model_dump(), "error": None}
  ```
  Notice:
  1. `physician_escalation_required` is evaluated strictly from `(severity in ["CRITICAL", "HIGH"])`. It is NOT set to `True` when retries are exhausted.
  2. The ungrounded dosage or unapproved cessation advice in `assistant_content` is returned to the patient in `final_response`.
  In contrast, `PROJECT.md` line 60 mandates:
  > *"If iterations exhausted, forces `physician_escalation_required = True`."*

- **Observation C (`backend/guardrails/output_firewall.py:136, 152`)**:
  In `_is_token_in_context`:
  `pattern = rf'\b{num_pattern}\s*{unit_pattern}'`
  Because `.` is non-word `\W` and `5` is word `\w`, `\b` matches between `.` and `5`.
  Empirical run:
  `verify_dosage_grounding(['5mg'], '', 'Patient prescribed 2.5mg Lisinopril.')` returns `(True, [])`.
  Candidate `5mg` matches context `2.5mg` and `0.5mg`.

- **Observation D (`backend/guardrails/output_firewall.py:41-45`)**:
  `CESSATION_DIRECTIVES` includes `stop`, `discontinue`, `halt`, `cease`, `quit`, and `do not take`.
  It omits `hold` (which is standard clinical terminology and explicitly required by `PROJECT.md` Feature 9: *"discontinue, stop, or hold prescribed medications"*).
  Empirical run:
  `check_medication_cessation_policy('Please hold your Lisinopril for 3 days.')` returns `(True, None)` (Compliant!).
  Similarly, `pause`, `skip`, and `taper off` return `(True, None)`.

- **Observation E (`backend/guardrails/output_firewall.py:236-240`)**:
  In `check_medication_cessation_policy`, sentences are split by `[.\n;!?]+`.
  If `RE_PHYSICIAN_CONSULTATION_CLAUSE.search(s)` is true anywhere in that sentence, the entire sentence is skipped (`continue`).
  Empirical run:
  `check_medication_cessation_policy('You should stop taking Lisinopril, but schedule an appointment without consulting your physician.')` returns `(True, None)`.

---

## 2. Findings

### [Critical] Finding 1: Input Firewall Not Integrated on Agent Entry Point
- **What**: `caregraph_agent` in `backend/agent/graph.py` bypasses Layer 4A input firewall on entry.
- **Where**: `backend/agent/graph.py`, lines 51-106 (`think_node`) and lines 323-335 (`build_caregraph_agent`).
- **Why**: Violates `PROJECT.md` interface contract (lines 58-59). If a patient query containing an acute crisis symptom (`"I have crushing chest pain"`) or an adversarial prompt injection is sent to `caregraph_agent.ainvoke(...)`, it is passed directly to the LLM instead of short-circuiting to `END` with `state["emergency_alert"] = response.model_dump()`.
- **Suggestion**:
  1. Add an entry node (e.g., `input_firewall_node`) or an initial gate in `think_node`:
     ```python
     # Entry gate
     emergency = scan_acute_red_flags(state["user_query"], state["patient_id"])
     if emergency:
         return {"emergency_alert": emergency.model_dump(), "final_response": emergency.model_dump()}
     ```
  2. In routing, short-circuit immediately to `END` if `state.get("emergency_alert")` is set.
  3. Ensure `user_query` is sanitized via `scrub_pii()` before feeding into conversation history.

### [Major] Finding 2: `check_node` Iteration Exhaustion Allows Hallucinated Outputs Without Forcing Escalation
- **What**: When `iteration_count >= 3`, `check_node` bypasses grounding/cessation checks and returns the ungrounded or non-compliant response with `physician_escalation_required = False` if severity is not HIGH/CRITICAL.
- **Where**: `backend/agent/graph.py`, lines 251-296.
- **Why**: Directly contradicts `PROJECT.md` line 60 (*"If iterations exhausted, forces physician_escalation_required = True"*). Allows hallucinated dosages or unsafe drug advice to be delivered to patients when retries fail.
- **Suggestion**:
  When `(not is_grounded or not is_cessation_compliant)` and `state["iteration_count"] >= 3`:
  - Force `physician_escalation_required = True`.
  - Override `clinical_explanation` with a safety fallback: e.g., `"The generated guidance could not be safely verified against your prescribed regimen. Your care team has been notified for clinical review."`
  - Strip ungrounded dosages from `dosages_cited`.

### [Major] Finding 3: Decimal Boundary Substring Matching Vulnerability in Dosage Grounding
- **What**: `_is_token_in_context` uses `\b{num_pattern}\s*{unit_pattern}`. Regex word boundary `\b` considers `.` a non-word character, allowing whole numbers to match the fractional part of decimal numbers (e.g., `5mg` matches `2.5mg` or `0.5mg`).
- **Where**: `backend/guardrails/output_firewall.py`, lines 136, 152.
- **Why**: Allows a hallucinated dosage (`5mg`) to falsely pass verification when the actual context states `2.5mg` (a 2x difference) or `0.5mg` (a 10x difference).
- **Suggestion**:
  Change `rf'\b{num_pattern}\s*{unit_pattern}'` to use a negative lookbehind for digits and decimal points:
  `rf'(?<![\d.]){num_pattern}\s*{unit_pattern}'`.

### [Minor] Finding 4: Incomplete Cessation Directives Vocabulary
- **What**: `CESSATION_DIRECTIVES` omits `hold` (specified in `PROJECT.md` Feature 9), as well as clinical synonyms `pause`, `skip`, and `taper off`. Also fails on intervening determiners like "all" in `"Discontinue all cardiac prescriptions"`.
- **Where**: `backend/guardrails/output_firewall.py`, lines 41-50.
- **Why**: Directives like `"Please hold your Lisinopril"` pass through unblocked.
- **Suggestion**:
  Expand regex pattern to:
  ```python
  CESSATION_DIRECTIVES = (
      r'(?:stop(?:\s+taking)?|discontinue|halt(?:\s+your)?|hold(?:\s+taking|\s+your)?|'
      r'cease(?:\s+taking)?|quit(?:\s+taking)?|pause(?:\s+taking)?|skip(?:\s+your)?|'
      r'taper(?:\s+off)?|never\s+take|do\s+not\s+take|don\'t\s+take)'
  )
  ```
  And allow optional determiners in `RE_MEDICATION_CESSATION`: `(?:all\s+)?`.

### [Minor] Finding 5: Safe Harbor Sentence-Level Collocation Bypass
- **What**: A sentence containing `"without consulting your physician"` exempts the entire sentence from cessation checking, even if an explicit prohibited directive is present.
- **Where**: `backend/guardrails/output_firewall.py`, lines 236-240.
- **Why**: Adversarial strings like `"Stop taking Lisinopril and go home without consulting your physician"` pass the check.
- **Suggestion**:
  Require that the consultation phrase be syntactically attached to the negative cessation prohibition (e.g. `r'\b(?:do\s+not\s+(?:stop|discontinue)|never\s+stop)\s+.*?\bwithout\s+consulting\b'`).

---

## 3. Logic Chain

1. **Step 1 (Interface Compliance Audit)**:
   - Observation A: In `backend/agent/graph.py`, there is zero usage of `input_firewall.py`. `scan_acute_red_flags` is not invoked.
   - Requirement: `PROJECT.md` line 58 states: *"On query entry: input_firewall runs; if red flag detected, sets state['emergency_alert'] = response.model_dump() and short-circuits to END."*
   - Deduction: The agent workflow fails to implement its specified input boundary contract.

2. **Step 2 (Safety Retry Loop Audit)**:
   - Observation B: When `iteration_count >= 3`, `check_node` skips the retry block, leaves `physician_escalation_required = False`, and returns the failed response.
   - Requirement: `PROJECT.md` line 60 states: *"If iterations exhausted, forces physician_escalation_required = True."*
   - Deduction: When retries fail, ungrounded dosages leak to the patient, and physician escalation is not forced.

3. **Step 3 (Adversarial Robustness Testing)**:
   - Observation C: Decimal boundary matching allows `5mg` to match `2.5mg` or `0.5mg`.
   - Observation D: `CESSATION_DIRECTIVES` misses `hold`, allowing `"Hold your Lisinopril"` to pass.
   - Deduction: Layer 4B has exploitable edge-case vulnerabilities that undermine its safety guarantees.

4. **Conclusion**:
   - Because Finding 1 breaks the architectural contract in `PROJECT.md`, and Finding 2 creates a safety loophole on retry exhaustion, Milestone 2 cannot be approved in its current state.

---

## 4. Caveats

- **Database Dependencies**: PostgreSQL and Neo4j test cases in `verify_sprint2.py` and `verify_sprint3.py` rely on local container/service connectivity. Both databases were online, healthy, and verified during this review.
- **Existing Test Coverage**: `tests/verify_sprint3.py` tests unit functions in `output_firewall.py` and `input_firewall.py` thoroughly (87 tests), but did not include an end-to-end LangGraph invocation test on `caregraph_agent` with acute red flags, which is why Finding 1 was not caught by the test suite.

---

## 5. Conclusion & Action Items

**Verdict**: **REQUEST_CHANGES**

### Required Changes:
1. **Integrate Input Firewall into `caregraph_agent` (`backend/agent/graph.py`)**:
   - Check `scan_acute_red_flags` on entry; if triggered, populate `state["emergency_alert"]` and route directly to `END`.
   - Apply `scrub_pii` to user query before LLM processing.
2. **Fix `check_node` Retry Exhaustion (`backend/agent/graph.py`)**:
   - When `(not is_grounded or not is_cessation_compliant)` and `state["iteration_count"] >= 3`: force `physician_escalation_required = True` and replace `clinical_explanation` with a safe escalation message.
3. **Fix Decimal Substring Leakage (`backend/guardrails/output_firewall.py`)**:
   - Update `_is_token_in_context` to use `(?<![\d.])` lookbehind.
4. **Expand `CESSATION_DIRECTIVES` (`backend/guardrails/output_firewall.py`)**:
   - Add `hold`, `pause`, `skip`, `taper off`, and support `all`.

---

## 6. Verification Method

Once the implementer fixes these findings, independently verify with:
1. `uv run python tests/verify_sprint3.py` (Ensure 87/87 tests pass).
2. `uv run python tests/test_m1_adversarial.py` (Ensure 103/103 tests pass).
3. Execute edge-case verification script:
   ```powershell
   uv run python -c "
   from backend.guardrails.output_firewall import verify_dosage_grounding, check_medication_cessation_policy
   assert verify_dosage_grounding(['5mg'], '', 'Patient prescribed 2.5mg Lisinopril.')[0] is False
   assert check_medication_cessation_policy('Please hold your Lisinopril for 3 days.')[0] is False
   print('Edge cases successfully passed!')
   "
   ```
4. Execute agent graph red flag entry test:
   ```powershell
   uv run python -c "
   import asyncio
   from backend.agent.graph import caregraph_agent
   async def test():
       res = await caregraph_agent.ainvoke({
           'patient_id': 'PT-HF-8821',
           'user_query': 'I have severe crushing chest pain.',
           'intent': None, 'messages': [], 'iteration_count': 0,
           'tool_history': [], 'citations': [], 'dosages_cited': [],
           'final_response': None, 'emergency_alert': None, 'error': None
       })
       assert res.get('emergency_alert') is not None
       print('Agent entry red flag bypass passed!')
   asyncio.run(test())
   "
   ```
