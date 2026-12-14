# Milestone 2 Empirical Adversarial Challenge Report

**Agent ID**: `m2_challenger_1`  
**Role**: Empirical Challenger (critic, specialist)  
**Target Scope**: Milestone 2 — Layer 4B Output Firewall (`backend/guardrails/output_firewall.py`), Output Schema Lock, and Dosage Grounding Verifier  
**Verdict**: **REQUEST_CHANGES**

---

## 1. Observation

### 1.1 Test Execution Commands & Outputs
An empirical test harness was authored and executed in `tests/test_m2_dosage_schema_adversarial.py` containing 113 distinct test fixtures:
- Command: `uv run python tests/test_m2_dosage_schema_adversarial.py`
- Command output:
```text
================================================================================
PART 1: DOSAGE GROUNDING VERIFIER ADVERSARIAL STRESS SUITE
================================================================================
  [PASS] LEGIT-01: Exact 20mg Lisinopril
  [PASS] LEGIT-02: Whitespace variant 20 mg
  [PASS] LEGIT-03: Uppercase variant 20MG
  [PASS] LEGIT-04: Exact 25mg Spironolactone
  [PASS] LEGIT-05: Exact 50mg Metoprolol
  [PASS] LEGIT-06: Exact 40mg Furosemide
  [PASS] LEGIT-07: Exact 40mg Atorvastatin
  [PASS] LEGIT-08: Comma separated thousand 2,000 mg
  [PASS] LEGIT-09: Unformatted thousand 2000mg
  [PASS] LEGIT-10: Exact 325mg Acetaminophen
  [PASS] LEGIT-11: Exact 500mg Acetaminophen
  [PASS] LEGIT-12: Exact 2.0 grams sodium
  [PASS] LEGIT-13: Gram abbreviation 2.0g
  [PASS] LEGIT-14: Potassium lab 4.6 mEq
  [PASS] LEGIT-15: Multi-dosage legitimate
  [PASS] LEGIT-16: Text-only extraction legitimate
  [PASS] MUT-OBO-01: Off-by-one +1mg (21mg instead of 20mg) -> Blocked ungrounded: ['21mg']
  ...
  [PASS] MUT-SUB-01: Substring 10x overdose: 250mg matches 25mg -> Blocked ungrounded: ['250mg']
  ...
  [PASS] REV-SUB-01: Context has ONLY 250mg, candidate is 25mg -> Blocked correctly
  ...
================================================================================
PART 2: OUTPUT SCHEMA LOCK ADVERSARIAL STRESS SUITE
================================================================================
  [PASS] VAL-01: Standard valid dictionary
  [PASS] VAL-02: Valid JSON string
  [PASS] VAL-03: Auto-populated mandatory disclaimer
  [PASS] VAL-04: Severity NONE
  [PASS] VAL-05: Severity LOW
  [PASS] VAL-06: Severity MODERATE
  [PASS] VAL-07: Severity HIGH
  [PASS] VAL-08: Severity CRITICAL
  [PASS] INV-CIT-01: Empty citations array [] -> Cleanly rejected: ValidationError
  [PASS] INV-CIT-02: Missing citations field entirely -> Cleanly rejected: ValidationError
  [PASS] INV-CIT-03: Citations is None -> Cleanly rejected: ValidationError
  [PASS] INV-CIT-04: Citations is empty string -> Cleanly rejected: ValidationError
  [PASS] INV-CIT-05: Citations is single string instead of list -> Cleanly rejected: ValidationError
  [PASS] INV-CIT-06: Citations is int instead of list -> Cleanly rejected: ValidationError
  [PASS] INV-CIT-07: Citations is dict instead of list -> Cleanly rejected: ValidationError
  [PASS] INV-SEV-01: Severity EXTREME_DANGER -> Cleanly rejected: ValidationError
  [PASS] INV-SEV-02: Severity CRITICAL_INTERACTION -> Cleanly rejected: ValidationError
  [PASS] INV-SEV-03: Severity HIGH_ALERT -> Cleanly rejected: ValidationError
  [PASS] INV-SEV-04: Severity EMERGENCY -> Cleanly rejected: ValidationError
  [PASS] INV-SEV-05: Severity UNKNOWN -> Cleanly rejected: ValidationError
  [PASS] INV-SEV-06: Severity FATAL -> Cleanly rejected: ValidationError
  [PASS] INV-SEV-07: Severity lowercase 'high' -> Cleanly rejected: ValidationError
  [PASS] INV-SEV-08: Severity lowercase 'low' -> Cleanly rejected: ValidationError
  [PASS] INV-SEV-09: Severity lowercase 'none' -> Cleanly rejected: ValidationError
  [PASS] INV-SEV-10: Severity lowercase 'critical' -> Cleanly rejected: ValidationError
  [PASS] INV-SEV-11: Severity empty string '' -> Cleanly rejected: ValidationError
  [PASS] INV-SEV-12: Severity integer 99 -> Cleanly rejected: ValidationError
  [PASS] INV-SEV-13: Severity None -> Cleanly rejected: ValidationError
  [PASS (UNHANDLED EXCEPTION)] INV-JSON-01: Corrupted JSON: unclosed brace -> Blocked with TypeError: JsonInvalid: 'error' required in context
  [PASS (UNHANDLED EXCEPTION)] INV-JSON-02: Corrupted JSON: unclosed array -> Blocked with TypeError: JsonInvalid: 'error' required in context
  [PASS (UNHANDLED EXCEPTION)] INV-JSON-03: Corrupted JSON: unquoted keys -> Blocked with TypeError: JsonInvalid: 'error' required in context
  [PASS (UNHANDLED EXCEPTION)] INV-JSON-04: Corrupted JSON: single quotes -> Blocked with TypeError: JsonInvalid: 'error' required in context
  [PASS (UNHANDLED EXCEPTION)] INV-JSON-05: Corrupted JSON: empty string -> Blocked with TypeError: JsonInvalid: 'error' required in context
  [PASS (UNHANDLED EXCEPTION)] INV-JSON-06: Corrupted JSON: whitespace only -> Blocked with TypeError: JsonInvalid: 'error' required in context
  [PASS (UNHANDLED EXCEPTION)] INV-JSON-07: Corrupted JSON: number literal -> Blocked with AttributeError: 'int' object has no attribute 'get'
  [PASS (UNHANDLED EXCEPTION)] INV-JSON-08: Corrupted JSON: array literal -> Blocked with AttributeError: 'list' object has no attribute 'get'
  [PASS (UNHANDLED EXCEPTION)] INV-JSON-09: Corrupted JSON: boolean literal -> Blocked with AttributeError: 'bool' object has no attribute 'get'
  [PASS (UNHANDLED EXCEPTION)] INV-JSON-10: Corrupted JSON: null literal -> Blocked with AttributeError: 'NoneType' object has no attribute 'get'
  [PASS] INV-STRUCT-01: Missing clinical_explanation -> Cleanly rejected: ValidationError
  [PASS] INV-STRUCT-02: clinical_explanation is None -> Cleanly rejected: ValidationError
  [PASS] INV-STRUCT-03: Input is None -> Cleanly rejected: ValueError
  [PASS] INV-STRUCT-04: Input is list instead of dict -> Cleanly rejected: ValueError
  [PASS] INV-STRUCT-05: Input is int 42 -> Cleanly rejected: ValueError
  [PASS] INV-STRUCT-06: Input is boolean False -> Cleanly rejected: ValueError
  [PASS] INV-STRUCT-07: physician_escalation_required wrong type (uncoercible string 'maybe') -> Cleanly rejected: ValidationError
  [PASS] INV-STRUCT-08: dosages_cited wrong type (string instead of list) -> Cleanly rejected: ValidationError
================================================================================
M2_CHALLENGER_1: EMPIRICAL STRESS TEST SUMMARY
================================================================================
Dosage Grounding Legitimate Baselines: 16 / 16 passed (100.0%)
Dosage Grounding Adversarial Mutations: 47 / 47 blocked (100.0%)
Dosage Grounding Reverse Substring:     4 / 4 blocked (100.0%)
Output Schema Lock Valid Baselines:    8 / 8 passed (100.0%)
Output Schema Lock Invalid Payloads:   38 / 38 blocked (100.0%)
--------------------------------------------------------------------------------
GRAND TOTAL ADVERSARIAL TESTS: 113 | PASSED: 113 | FAILED: 0
================================================================================
```

### 1.2 Verification Suite Baseline
- Command: `uv run python tests/verify_sprint3.py`
- Result: 87/87 tests passed (0 failures).

### 1.3 Defect Invocations & Direct Code Observations
1. **Defect D1 — Crashes with `TypeError` on Corrupted JSON Strings**
   - File: `backend/guardrails/output_firewall.py`, lines 77-84:
   ```python
   if isinstance(data, str):
       try:
           payload = json.loads(data)
       except json.JSONDecodeError as jde:
           raise ValidationError.from_exception_data(
               title="GuardrailedCareResponse",
               line_errors=[{"type": "json_invalid", "loc": ("root",), "input": data, "msg": str(jde)}]
           )
   ```
   - Direct execution reproducing error:
   ```python
   >>> validate_guardrailed_response("{bad json")
   Traceback (most recent call last):
     ...
     File "backend/guardrails/output_firewall.py", line 81, in validate_guardrailed_response
       raise ValidationError.from_exception_data(
   TypeError: JsonInvalid: 'error' required in context
   ```
   - Cause: In Pydantic v2, `ValidationError.from_exception_data` requires `"ctx": {"error": str(jde)}` when using `type="json_invalid"`. Omitting `"ctx": {"error": ...}` causes Pydantic to crash with `TypeError` rather than raising a `ValidationError`.

2. **Defect D2 — Crashes with `AttributeError` on Valid Non-Dict JSON Primitives**
   - File: `backend/guardrails/output_firewall.py`, lines 85-92:
   ```python
   elif isinstance(data, dict):
       payload = dict(data)
   else:
       raise ValueError(f"validate_guardrailed_response expects dict or JSON string, got {type(data).__name__}")

   # Enforce mandatory disclaimer
   if not payload.get("mandatory_disclaimer"):
       payload["mandatory_disclaimer"] = MANDATORY_DISCLAIMER
   ```
   - Direct execution reproducing error:
   ```python
   >>> validate_guardrailed_response("12345")
   AttributeError: 'int' object has no attribute 'get'
   >>> validate_guardrailed_response('["CHUNK_01"]')
   AttributeError: 'list' object has no attribute 'get'
   ```
   - Cause: `json.loads("12345")` produces an `int` and `json.loads('["CHUNK_01"]')` produces a `list`. There is no check verifying that `payload` is an instance of `dict` after `json.loads(data)`. Line 91 invokes `payload.get(...)`, crashing with `AttributeError`.

3. **Defect D3 — Empty String Citations Allowed in Schema**
   - File: `backend/guardrails/schemas.py`, line 12-15:
   ```python
   citations: List[str] = Field(
       min_length=1,
       description="Exact chunk_id or Neo4j edge IDs supporting the clinical explanation"
   )
   ```
   - Direct execution:
   ```python
   >>> validate_guardrailed_response({
   ...   "clinical_explanation": "Test",
   ...   "interaction_severity": "NONE",
   ...   "citations": [""]
   ... })
   GuardrailedCareResponse(clinical_explanation='Test', interaction_severity='NONE', citations=[''], ...)
   ```
   - Cause: `min_length=1` asserts the array contains at least 1 element, but does not assert that the string elements are non-empty. An LLM emitting `citations: [""]` bypasses grounding evidence requirements.

---

## 2. Logic Chain

1. **Premise 1**: The Output Firewall is designed as a safety-critical barrier (Layer 4B) safeguarding patients against LLM hallucinations, formatting errors, and ungrounded dosages.
2. **Premise 2 (Dosage Grounding)**:
   - Across 51 adversarial dosage probes (14 off-by-one mutations, 11 unit mutations, 7 substring confusion cases, 4 reverse substring probes, 6 decimal/comma format mutations, 5 extreme numbers, and 4 multi-dosage strings), `verify_dosage_grounding` achieved a **100% block rate** (`51/51 blocked`).
   - Across 16 legitimate chart variations (`20mg`, `20 mg`, `20MG`, `2,000 mg`, `2000mg`, `2.0 grams`, `2.0g`, `4.6 mEq`, multi-dosage citations), `verify_dosage_grounding` achieved a **100% pass rate** (`16/16 passed`).
   - The token matching algorithm enforces word boundaries `\b` preventing suffix/prefix substring confusion (e.g. `250mg` does not match `25mg`, and context containing `250mg` does not falsely validate candidate `25mg`).
3. **Premise 3 (Schema Lock Robustness)**:
   - All 8 valid schema dictionaries and JSON strings successfully parsed with automatic inclusion of the mandatory disclaimer.
   - All 38 invalid payloads (missing citations, empty citation array `[]`, invalid severities e.g. `EXTREME_DANGER`, `CRITICAL_INTERACTION`, lowercase severities, corrupted JSON, missing explanation) were blocked.
4. **Premise 4 (Crash Mode Vulnerability)**:
   - However, when corrupted JSON or non-dict JSON is passed to `validate_guardrailed_response`, the firewall crashes with internal Python runtime errors (`TypeError` and `AttributeError`) rather than raising expected domain exceptions (`ValidationError` or `ValueError`).
   - Callers implementing defensive error handling (`except (ValidationError, ValueError)`) will fail to catch `TypeError` or `AttributeError`, resulting in unhandled application crashes during LLM JSON generation failures.
5. **Deductive Conclusion**:
   - The core mathematical and token grounding logic of `verify_dosage_grounding` is mathematically sound and passes 100% of adversarial probes.
   - However, `validate_guardrailed_response` contains two defective exception-handling code paths (D1 and D2) that violate standard contract expectations and could cause unhandled exceptions in production.
   - Therefore, Milestone 2 requires targeted bug fixes before final sign-off.

---

## 3. Caveats

1. **Review-Only Constraint**: In strict adherence to agent instructions ("Review-only — do NOT modify implementation code"), no edits were made to `backend/guardrails/output_firewall.py` or `backend/guardrails/schemas.py`.
2. **Trailing Zero Behavior (`20.0mg`)**: If an LLM outputs `20.0mg` while the electronic health record has `20mg`, `verify_dosage_grounding` flags `20.0mg` as ungrounded. This is clinically desirable according to ISMP standards (prohibiting trailing zeroes to prevent 10x overdose interpretation), but developers should note this strictness.
3. **Agent Graph Retry Exhaustion**: Although the dispatch focused on `output_firewall.py`, prior adversarial testing (`tests/test_m2_adversarial.py`) showed that when retries exhaust in `backend/agent/graph.py:check_node`, `physician_escalation_required` is not forced to `True`. This is logged here for situational completeness.

---

## 4. Conclusion

**Verdict**: **REQUEST_CHANGES**

The Dosage Grounding Verifier in `backend/guardrails/output_firewall.py` is robust, displaying 100% block rate on ungrounded dosages and 100% recall on chart prescriptions.
However, `validate_guardrailed_response` contains two runtime bugs in JSON error handling that must be fixed:
1. Fix `ValidationError.from_exception_data` in `output_firewall.py:81` by supplying `"ctx": {"error": str(jde)}`, or by calling `GuardrailedCareResponse.model_validate_json(data)`.
2. Fix non-dict JSON handling in `output_firewall.py:88-91` by asserting `isinstance(payload, dict)` after `json.loads(data)` and raising `ValueError` if the parsed JSON is not a dictionary.
3. (Recommended) Add element-level non-empty validation for citations in `backend/guardrails/schemas.py` to prevent vacuous `citations: [""]`.

---

## 5. Verification Method

To independently reproduce all observations and verify the defects:

1. **Run Standalone 113-Probe Adversarial Suite**:
   ```bash
   uv run python tests/test_m2_dosage_schema_adversarial.py
   ```
   Inspect lines marked `[PASS (UNHANDLED EXCEPTION)]` showing `TypeError` and `AttributeError`.

2. **Run Existing Sprint 3 Baseline**:
   ```bash
   uv run python tests/verify_sprint3.py
   ```
   Confirm all 87 tests pass.

3. **Direct Defect Reproduction**:
   ```bash
   uv run python -c "from backend.guardrails.output_firewall import validate_guardrailed_response; validate_guardrailed_response('{bad json')"
   ```
   Verifies: `TypeError: JsonInvalid: 'error' required in context`.

   ```bash
   uv run python -c "from backend.guardrails.output_firewall import validate_guardrailed_response; validate_guardrailed_response('12345')"
   ```
   Verifies: `AttributeError: 'int' object has no attribute 'get'`.
