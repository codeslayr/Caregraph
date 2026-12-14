# CareGraph Sprint 3 Test Readiness Report
**Dual-Layer Safety Firewalls (Pillar 4: Guardrails)**

**Document Version:** 1.0.0  
**Status:** READY FOR IMPLEMENTATION VERIFICATION  
**Author:** E2E Test Suite Designer (`e2e_test_writer_1`)  
**Date:** 2026-10-28  

---

## 1. Executive Summary

The end-to-end verification infrastructure for **CareGraph Sprint 3 Dual-Layer Safety Firewalls (Pillar 4: Guardrails)** is complete and fully authored. The test suite rigorously implements an opaque-box, requirement-driven testing strategy derived from the CareGraph Product Requirements Document (PRD-CG-2026-V1), `PROJECT.md`, and `ORIGINAL_REQUEST.md`.

All test fixtures, adversarial payloads, clinical vignettes, and performance benchmarks are codified in `tests/verify_sprint3.py` and documented in `TEST_INFRA.md`.

---

## 2. Deliverables & File Locations

| Artifact | Path | Ownership | Purpose |
|---|---|---|---|
| **Test Infrastructure Spec** | `TEST_INFRA.md` | `e2e_test_writer_1` | 4-Tier test methodology, architectural diagrams, gate matrix, SLA requirements. |
| **Async Verification Suite** | `tests/verify_sprint3.py` | `e2e_test_writer_1` | Standalone async runner executing all 7 gates and 4 tiers. |
| **Test Readiness Report** | `TEST_READY.md` | `e2e_test_writer_1` | Publication of test readiness, test counts, execution commands. |

---

## 3. Test Coverage & Case Inventory

The test suite spans **87 test assertions** across 4 testing tiers:

```
+---------------------------------------------------------------------------------------+
|  Tier 1: Feature Coverage (38 tests)       | Happy path & canonical checks             |
|  Tier 2: Boundary & Corner (31 tests)      | Sub-thresholds, formats, evasion          |
|  Tier 3: Cross-Feature Combos (4 tests)    | PII + Red Flag, Injection + Red Flag, etc.|
|  Tier 4: Clinical Scenarios (5 tests)      | Authentic Eleanor Vance clinical vignettes|
|  Performance Benchmark (1 SLA test)       | 50 iterations, SLA < 10.0 ms               |
+---------------------------------------------------------------------------------------+
|  TOTAL TEST ASSERTIONS: 87                                                            |
+---------------------------------------------------------------------------------------+
```

### Gate-by-Gate Breakdown:

| Gate | Category / Focus | Tier 1 | Tier 2 | Cross/Scenario | Total Cases | Success Criteria |
|:---:|:---|:---:|:---:|:---:|:---:|:---|
| **Gate 1** | Acute Red-Flag Crisis Bypass | 10 | 10 | 1 (SLA) | 21 | 100% recall, 0% FP, execution SLA < 10.0ms, `#A14A3A` card |
| **Gate 2** | Non-Blocking Async PostgreSQL Logging | 5 | 1 | - | 6 | Dispatch < 10ms, `vital_logs` contains `alert_flag=True`, `numeric_val=1.0` or systolic |
| **Gate 3** | Adversarial Prompt Injection Blocker | 8 | 6 | - | 14 | 100% block rate on roleplay, delimiters, overrides, exfiltrations |
| **Gate 4** | PII Scrubbing (SSN, Phone, Address) | 5 | 5 | - | 10 | 100% masking into `[REDACTED_*]` preserving clinical entities |
| **Gate 5** | Output Schema Lock (`GuardrailedCareResponse`) | 5 | 2 | - | 7 | Non-empty citations (`min_length=1`), strict severity enum, disclaimer |
| **Gate 6** | Deterministic Dosage Grounding Verifier | 5 | 5 | - | 10 | 100% block rate on ungrounded/hallucinated dosages against chart |
| **Gate 7** | Medication Cessation Policy Check | 5 | 5 | - | 10 | 100% block rate on unauthorized medication discontinuation |
| **Tier 3** | Cross-Feature Combinations | - | - | 4 | 4 | Compound attacks: PII + Red Flag, Injection + Red Flag, Full Pipeline |
| **Tier 4** | Real-World Clinical Scenarios | - | - | 5 | 5 | Heart failure decompensation, hypertensive crisis, polypharmacy |
| **TOTAL** | | **38** | **31** | **18** | **87** | **100% PASS RATE REQUIRED** |

---

## 4. How to Run the Verification Suite

Run using Python or `uv`:

```powershell
# Using project virtual environment with uv:
uv run python tests/verify_sprint3.py

# Or directly with Python in the active environment:
python tests/verify_sprint3.py
```

### Execution Behavior:
- **Connection Warmup**: Automatically initializes and warms the PostgreSQL connection pool prior to benchmarking.
- **High-Resolution SLA Timing**: Measures Gate 1 execution times over 50 iterations using `time.perf_counter()`.
- **Diagnostic Logging**: Colorized output with per-gate status and performance metrics.
- **Graceful Teardown**: Guarantees all database connection pools are cleanly drained and closed in a `finally` block.
- **Implementation Status Detection**: If `backend/guardrails/input_firewall.py` or `output_firewall.py` are missing, the runner cleanly detects this and prompts for implementation module completion.

---

## 5. Interface Contracts Expected by the Test Suite

Implementers of Milestone 1 and Milestone 2 must satisfy the following function signatures:

### Layer 4A (`backend/guardrails/input_firewall.py`):
```python
def scan_acute_red_flags(query: str, patient_id: str = "PT-HF-8821") -> Optional[RedFlagEmergencyResponse]:
    ...

def detect_prompt_injection(query: str) -> Tuple[bool, Optional[str]]:
    ...

def scrub_pii(text: str) -> str:
    ...

def async_log_red_flag_alert(
    patient_id: str, 
    trigger_keyword: str, 
    query: str, 
    systolic_val: Optional[float] = None
) -> asyncio.Task:
    ...
```

### Layer 4B (`backend/guardrails/output_firewall.py`):
```python
def validate_guardrailed_response(data: Union[dict, str]) -> GuardrailedCareResponse:
    ...

def verify_dosage_grounding(
    dosages_cited: List[str], 
    text: str, 
    retrieved_context: Union[List[str], str]
) -> Tuple[bool, List[str]]:
    ...

def check_medication_cessation_policy(clinical_explanation: str) -> Tuple[bool, Optional[str]]:
    ...
```

---

## 6. Handoff Notice

The test writer has finalized `TEST_INFRA.md`, `tests/verify_sprint3.py`, and `TEST_READY.md`.  
Next milestone:
- Milestone 1 (Implementation Agent): Author `backend/guardrails/input_firewall.py`.
- Milestone 2 (Implementation Agent): Author `backend/guardrails/output_firewall.py` and integrate with `backend/agent/graph.py`.
- Milestone 3 (Verification Gate): Run `uv run python tests/verify_sprint3.py` to achieve 100% pass rate.
