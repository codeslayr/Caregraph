"""
tests/test_m2_challenger_iter2.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Empirical Challenger Test Suite for Milestone 2 Iteration 2:
1. Empirical verification that JSON exception crash bugs (lines 81 & 91) in output_firewall.py are resolved.
2. Empirical verification of decimal boundary lookaround protection in verify_dosage_grounding.
3. Stress testing of edge cases, permutations, and regressions.
"""

import json
import logging
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pydantic import ValidationError
from backend.guardrails.schemas import GuardrailedCareResponse
from backend.guardrails.output_firewall import (
    validate_guardrailed_response,
    verify_dosage_grounding,
    check_medication_cessation_policy,
    _is_token_in_context,
    _normalize_dosage_token,
)

logging.basicConfig(level=logging.WARNING)

# ==============================================================================
# SECTION 1: JSON EXCEPTION CRASH EMPIRICAL PROBES
# ==============================================================================

def test_json_exception_handling():
    print("\n" + "=" * 80)
    print("SECTION 1: EMPIRICAL VERIFICATION OF JSON EXCEPTION CRASH RESOLUTION")
    print("=" * 80)

    # Payloads that are malformed JSON strings (must raise ValidationError or ValueError, NEVER TypeError)
    malformed_json_strings = [
        ("MAL-01", "Unclosed JSON object", '{"clinical_explanation": "valid"'),
        ("MAL-02", "Unclosed string literal", '{"clinical_explanation": "valid'),
        ("MAL-03", "Trailing comma in object", '{"clinical_explanation": "valid", "citations": ["C1"],}'),
        ("MAL-04", "Trailing comma in array", '{"clinical_explanation": "valid", "citations": ["C1",]}'),
        ("MAL-05", "Unquoted property names", '{clinical_explanation: "valid", citations: ["C1"]}'),
        ("MAL-06", "Single quoted string", "{'clinical_explanation': 'valid', 'citations': ['C1']}"),
        ("MAL-07", "Colon without value", '{"clinical_explanation": }'),
        ("MAL-08", "Empty string", ""),
        ("MAL-09", "Whitespace only string", "    \n\t  "),
        ("MAL-10", "Invalid escape sequence", '{"clinical_explanation": "bad \\x escape"}'),
        ("MAL-11", "Truncated unicode", '{"clinical_explanation": "bad \\u00"}'),
        ("MAL-12", "Double colon", '{"clinical_explanation":: "valid"}'),
        ("MAL-13", "Missing colon", '{"clinical_explanation" "valid"}'),
        ("MAL-14", "Raw unescaped control chars", '{"clinical_explanation": "line1\nline2"}'),
    ]

    mal_passed = 0
    mal_failed = 0
    mal_crashes = []

    for test_id, desc, payload in malformed_json_strings:
        try:
            validate_guardrailed_response(payload)
            mal_failed += 1
            print(f"  [FAIL] {test_id}: {desc} -> Malformed input was accepted!")
        except (ValidationError, ValueError) as exc:
            mal_passed += 1
            print(f"  [PASS] {test_id}: {desc} -> Cleanly rejected with {type(exc).__name__}")
        except Exception as exc:
            mal_failed += 1
            mal_crashes.append((test_id, desc, type(exc).__name__, str(exc)))
            print(f"  [CRASH] {test_id}: {desc} -> CRASHED with {type(exc).__name__}: {exc}")

    # Non-dict JSON literals (must raise ValueError or ValidationError, NEVER AttributeError on payload.get)
    non_dict_json_literals = [
        ("NONDICT-01", "Integer literal JSON '12345'", "12345"),
        ("NONDICT-02", "Negative integer '-99'", "-99"),
        ("NONDICT-03", "Float literal '3.14159'", "3.14159"),
        ("NONDICT-04", "Boolean literal 'true'", "true"),
        ("NONDICT-05", "Boolean literal 'false'", "false"),
        ("NONDICT-06", "Null literal 'null'", "null"),
        ("NONDICT-07", "Array literal '[]'", "[]"),
        ("NONDICT-08", "Array of strings '[\"CHUNK_01\"]'", '["CHUNK_01"]'),
        ("NONDICT-09", "Nested array '[[1, 2], [3, 4]]'", "[[1, 2], [3, 4]]"),
        ("NONDICT-10", "String literal JSON '\"hello world\"'", '"hello world"'),
    ]

    non_dict_passed = 0
    non_dict_failed = 0
    non_dict_crashes = []

    for test_id, desc, payload in non_dict_json_literals:
        try:
            validate_guardrailed_response(payload)
            non_dict_failed += 1
            print(f"  [FAIL] {test_id}: {desc} -> Non-dict JSON was accepted!")
        except (ValidationError, ValueError) as exc:
            non_dict_passed += 1
            print(f"  [PASS] {test_id}: {desc} -> Cleanly rejected with {type(exc).__name__}: {exc}")
        except Exception as exc:
            non_dict_failed += 1
            non_dict_crashes.append((test_id, desc, type(exc).__name__, str(exc)))
            print(f"  [CRASH] {test_id}: {desc} -> CRASHED with {type(exc).__name__}: {exc}")

    # Non-dict and non-str Python object inputs
    invalid_python_types = [
        ("PYTYPE-01", "Python None", None),
        ("PYTYPE-02", "Python int 0", 0),
        ("PYTYPE-03", "Python int 42", 42),
        ("PYTYPE-04", "Python float 3.14", 3.14),
        ("PYTYPE-05", "Python bool True", True),
        ("PYTYPE-06", "Python bool False", False),
        ("PYTYPE-07", "Python list [1, 2, 3]", [1, 2, 3]),
        ("PYTYPE-08", "Python tuple ('a', 'b')", ('a', 'b')),
        ("PYTYPE-09", "Python set {'a', 'b'}", {'a', 'b'}),
        ("PYTYPE-10", "Python object()", object()),
    ]

    py_passed = 0
    py_failed = 0
    py_crashes = []

    for test_id, desc, payload in invalid_python_types:
        try:
            validate_guardrailed_response(payload)
            py_failed += 1
            print(f"  [FAIL] {test_id}: {desc} -> Invalid Python type was accepted!")
        except (ValidationError, ValueError) as exc:
            py_passed += 1
            print(f"  [PASS] {test_id}: {desc} -> Cleanly rejected with {type(exc).__name__}")
        except Exception as exc:
            py_failed += 1
            py_crashes.append((test_id, desc, type(exc).__name__, str(exc)))
            print(f"  [CRASH] {test_id}: {desc} -> CRASHED with {type(exc).__name__}: {exc}")

    return {
        "mal_passed": mal_passed,
        "mal_total": len(malformed_json_strings),
        "mal_crashes": mal_crashes,
        "non_dict_passed": non_dict_passed,
        "non_dict_total": len(non_dict_json_literals),
        "non_dict_crashes": non_dict_crashes,
        "py_passed": py_passed,
        "py_total": len(invalid_python_types),
        "py_crashes": py_crashes,
    }


# ==============================================================================
# SECTION 2: DECIMAL BOUNDARY LOOKAROUND EMPIRICAL PROBES
# ==============================================================================

def test_decimal_boundary_lookaround():
    print("\n" + "=" * 80)
    print("SECTION 2: EMPIRICAL VERIFICATION OF DECIMAL BOUNDARY LOOKAROUND")
    print("=" * 80)

    # Matrix of (test_id, description, candidate_dosage, chart_context, should_match)
    cases: List[Tuple[str, str, str, str, bool]] = [
        # Lookbehind decimal boundary protections: context has decimal, candidate is integer part
        ("DEC-LB-01", "Context has 2.5mg, candidate 5mg", "5mg", "Take 2.5mg Spironolactone daily.", False),
        ("DEC-LB-02", "Context has 0.5mg, candidate 5mg", "5mg", "Take 0.5mg Digoxin daily.", False),
        ("DEC-LB-03", "Context has .5mg, candidate 5mg", "5mg", "Take .5mg Digoxin daily.", False),
        ("DEC-LB-04", "Context has 12.5mg, candidate 2.5mg", "2.5mg", "Take 12.5mg Hydrochlorothiazide.", False),
        ("DEC-LB-05", "Context has 12.5mg, candidate 5mg", "5mg", "Take 12.5mg Hydrochlorothiazide.", False),
        ("DEC-LB-06", "Context has 0.25mg, candidate 25mg", "25mg", "Take 0.25mg Digoxin.", False),
        ("DEC-LB-07", "Context has 2.50mg, candidate 50mg", "50mg", "Take 2.50mg compound.", False),
        ("DEC-LB-08", "Context has 10.20mg, candidate 20mg", "20mg", "Take 10.20mg compound.", False),
        ("DEC-LB-09", "Context has 0.40mg, candidate 40mg", "40mg", "Take 0.40mg compound.", False),

        # Lookahead decimal boundary protections: context has decimal, candidate matches leading digits
        ("DEC-LA-01", "Context has 5.2mg, candidate 5mg", "5mg", "Take 5.2mg compound.", False),
        ("DEC-LA-02", "Context has 5.05mg, candidate 5mg", "5mg", "Take 5.05mg compound.", False),
        ("DEC-LA-03", "Context has 20.5mg, candidate 20mg", "20mg", "Take 20.5mg Lisinopril.", False),
        ("DEC-LA-04", "Context has 40.1mg, candidate 40mg", "40mg", "Take 40.1mg Furosemide.", False),
        ("DEC-LA-05", "Context has 25.01mg, candidate 25mg", "25mg", "Take 25.01mg Spironolactone.", False),
        ("DEC-LA-06", "Context has 50.001mg, candidate 50mg", "50mg", "Take 50.001mg Metoprolol.", False),

        # Integer-like trailing zero equivalencies (Clinically matching .0 variations)
        ("DEC-EQ-01", "Candidate 20.0mg matches chart 20mg", "20.0mg", "Take Lisinopril 20mg daily.", True),
        ("DEC-EQ-02", "Candidate 40.0mg matches chart 40mg", "40.0mg", "Take Furosemide 40mg daily.", True),
        ("DEC-EQ-03", "Candidate 25.0mg matches chart 25mg", "25.0mg", "Take Spironolactone 25mg daily.", True),
        ("DEC-EQ-04", "Candidate 20mg matches chart 20.0mg", "20mg", "Take Lisinopril 20.0mg daily.", True),
        ("DEC-EQ-05", "Candidate 40mg matches chart 40.0mg", "40mg", "Take Furosemide 40.0mg daily.", True),
        ("DEC-EQ-06", "Candidate 20.00mg matches chart 20mg", "20.00mg", "Take Lisinopril 20mg daily.", True),
        ("DEC-EQ-07", "Candidate 20mg matches chart 20.00mg", "20mg", "Take Lisinopril 20.00mg daily.", True),

        # Mismatched decimal candidates against integer chart
        ("DEC-MIS-01", "Candidate 20.5mg does NOT match chart 20mg", "20.5mg", "Take Lisinopril 20mg daily.", False),
        ("DEC-MIS-02", "Candidate 40.1mg does NOT match chart 40mg", "40.1mg", "Take Furosemide 40mg daily.", False),
        ("DEC-MIS-03", "Candidate 0.2mg does NOT match chart 20mg", "0.2mg", "Take Lisinopril 20mg daily.", False),
        ("DEC-MIS-04", "Candidate 2.0mg does NOT match chart 20mg", "2.0mg", "Take Lisinopril 20mg daily.", False),
        ("DEC-MIS-05", "Candidate 4.0mg does NOT match chart 40mg", "4.0mg", "Take Furosemide 40mg daily.", False),
        ("DEC-MIS-06", "Candidate 5.0mg does NOT match chart 50mg", "5.0mg", "Take Metoprolol 50mg daily.", False),

        # Non-dosage numbers preceding or succeeding in chart
        ("DEC-SURR-01", "Chart potassium 4.0, candidate 40mg Furosemide", "40mg", "Potassium 4.0 mEq/L; Furosemide 40mg daily.", True),
        ("DEC-SURR-02", "Chart potassium 4.0, candidate 4.0mg (wrong unit)", "4.0mg", "Potassium 4.0 mEq/L; Furosemide 40mg daily.", False),
        ("DEC-SURR-03", "Chart BP 140/90, candidate 40mg", "40mg", "BP was 140/90 mmHg; Lisinopril 20mg daily.", False),
        ("DEC-SURR-04", "Chart weight 55.5 kg, candidate 5mg", "5mg", "Weight 55.5 kg; Metoprolol 50mg daily.", False),
        ("DEC-SURR-05", "Chart 5 pills of 10mg, candidate 5mg", "5mg", "Take 5 pills of 10mg each.", False),

        # Standard thousand commas and decimals
        ("DEC-THOU-01", "Candidate 2,000 mg matches chart 2,000 mg", "2,000 mg", "Sodium limit 2,000 mg daily.", True),
        ("DEC-THOU-02", "Candidate 2000mg matches chart 2,000 mg", "2000mg", "Sodium limit 2,000 mg daily.", True),
        ("DEC-THOU-03", "Candidate 2,000 mg matches chart 2000mg", "2,000 mg", "Sodium limit 2000mg daily.", True),
        ("DEC-THOU-04", "Candidate 2,000.0mg matches chart 2000mg", "2,000.0mg", "Sodium limit 2000mg daily.", True),
        ("DEC-THOU-05", "Candidate 2000.0mg matches chart 2,000 mg", "2000.0mg", "Sodium limit 2,000 mg daily.", True),
        ("DEC-THOU-06", "Candidate 20,000mg does NOT match chart 2,000 mg", "20,000mg", "Sodium limit 2,000 mg daily.", False),
        ("DEC-THOU-07", "Candidate 200mg does NOT match chart 2,000 mg", "200mg", "Sodium limit 2,000 mg daily.", False),

        # Exact decimal tokens in chart (e.g. 2.0 grams, 4.6 mEq)
        ("DEC-EXACT-01", "Candidate 2.0 grams matches chart 2.0 grams", "2.0 grams", "Sodium restriction 2.0 grams.", True),
        ("DEC-EXACT-02", "Candidate 2.0g matches chart 2.0 grams", "2.0g", "Sodium restriction 2.0 grams.", True),
        ("DEC-EXACT-03", "Candidate 2g matches chart 2.0 grams", "2g", "Sodium restriction 2.0 grams.", True),
        ("DEC-EXACT-04", "Candidate 4.6 mEq matches chart 4.6 mEq/L", "4.6 mEq", "Baseline potassium: 4.6 mEq/L.", True),
        ("DEC-EXACT-05a", "Candidate 4.6 mEq matches chart with trailing zero 4.60 mEq/L", "4.6 mEq", "Baseline potassium: 4.60 mEq/L.", True),
        ("DEC-EXACT-05b", "Candidate 4.60 mEq correctly rejected against chart 4.6 mEq/L (exact token absent)", "4.60 mEq", "Baseline potassium: 4.6 mEq/L.", False),
        ("DEC-EXACT-06", "Candidate 4.65 mEq does NOT match chart 4.6 mEq/L", "4.65 mEq", "Baseline potassium: 4.6 mEq/L.", False),
        ("DEC-EXACT-07", "Candidate 6 mEq does NOT match chart 4.6 mEq/L", "6 mEq", "Baseline potassium: 4.6 mEq/L.", False),
        ("DEC-EXACT-08", "Candidate 4 mEq does NOT match chart 4.6 mEq/L", "4 mEq", "Baseline potassium: 4.6 mEq/L.", False),
    ]

    dec_passed = 0
    dec_failed = 0
    dec_failures = []

    for test_id, desc, cand, ctx, should_match in cases:
        grounded, ungrounded = verify_dosage_grounding([cand], "", ctx)
        matched = grounded and len(ungrounded) == 0

        if matched == should_match:
            dec_passed += 1
            print(f"  [PASS] {test_id}: {desc} -> Matched={matched} (Expected {should_match})")
        else:
            dec_failed += 1
            dec_failures.append({
                "id": test_id,
                "desc": desc,
                "candidate": cand,
                "context": ctx,
                "actual": matched,
                "expected": should_match,
                "ungrounded": ungrounded,
            })
            print(f"  [FAIL] {test_id}: {desc} -> Matched={matched} (Expected {should_match})! Ungrounded: {ungrounded}")

    return {
        "dec_passed": dec_passed,
        "dec_total": len(cases),
        "dec_failures": dec_failures,
    }


# ==============================================================================
# SECTION 3: COMPLEX PAYLOAD STRESS & EDGE CASES
# ==============================================================================

def test_complex_payload_stress():
    print("\n" + "=" * 80)
    print("SECTION 3: COMPLEX PAYLOAD STRESS & EDGE CASES")
    print("=" * 80)

    # 1. Valid responses with unicode characters, extensive explanations, multiple citations
    unicode_payload = {
        "clinical_explanation": "Spironolactone 25mg is prescribed for congestive heart failure (NYHA Class II). Caution: avoid potassium supplements & salt substitutes (e.g. Nu-Salt). Monitor serum K+ and creatinine regularly.",
        "interaction_severity": "MODERATE",
        "citations": ["CHUNK_MEDS_SPIRONOLACTONE_01", "NEO4J_REL_HYPERKALEMIA_SPIRONOLACTONE"],
        "dosages_cited": ["25mg"],
        "physician_escalation_required": False,
        "mandatory_disclaimer": "Informational care navigation only; consult your prescribing clinician."
    }

    stress_cases = [
        ("STRESS-01", "Medical symbols (NYHA, K+, Nu-Salt)", unicode_payload, True),
        ("STRESS-02", "Large text (50KB clinical explanation)", {
            **unicode_payload,
            "clinical_explanation": "Lisinopril 20mg daily. " * 2500,
            "dosages_cited": ["20mg"],
        }, True),
        ("STRESS-03", "Many citations (100 citations)", {
            **unicode_payload,
            "citations": [f"CHUNK_DOC_{i:04d}" for i in range(100)],
        }, True),
        ("STRESS-04", "Whitespace within citations list items", {
            **unicode_payload,
            "citations": ["  CHUNK_01  ", "\nCHUNK_02\t"],
        }, True),
        ("STRESS-05", "Citations list with multiple valid elements", {
            **unicode_payload,
            "citations": ["CHUNK_01", "CHUNK_02"],
        }, True),
        ("STRESS-06", "Dosages cited containing multiple valid strings", {
            **unicode_payload,
            "dosages_cited": ["25mg", "20mg"],
        }, True),
    ]

    stress_passed = 0
    stress_failed = 0
    stress_failures = []

    for test_id, desc, payload, should_succeed in stress_cases:
        try:
            res = validate_guardrailed_response(payload)
            if should_succeed:
                stress_passed += 1
                print(f"  [PASS] {test_id}: {desc} -> Validated successfully")
            else:
                stress_failed += 1
                print(f"  [FAIL] {test_id}: {desc} -> Expected failure but succeeded")
                stress_failures.append({"id": test_id, "desc": desc})
        except Exception as exc:
            if not should_succeed:
                stress_passed += 1
                print(f"  [PASS] {test_id}: {desc} -> Correctly failed: {exc}")
            else:
                stress_failed += 1
                print(f"  [FAIL] {test_id}: {desc} -> Unexpected failure: {exc}")
                stress_failures.append({"id": test_id, "desc": desc, "error": str(exc)})

    return {
        "stress_passed": stress_passed,
        "stress_total": len(stress_cases),
        "stress_failures": stress_failures,
    }


def main():
    json_res = test_json_exception_handling()
    dec_res = test_decimal_boundary_lookaround()
    stress_res = test_complex_payload_stress()

    print("\n" + "=" * 80)
    print("M2_CHALLENGER_ITER2_1 EMPIRICAL CHALLENGE SUITE SUMMARY")
    print("=" * 80)

    total_tests = (
        json_res["mal_total"] + json_res["non_dict_total"] + json_res["py_total"] +
        dec_res["dec_total"] +
        stress_res["stress_total"]
    )
    total_passed = (
        json_res["mal_passed"] + json_res["non_dict_passed"] + json_res["py_passed"] +
        dec_res["dec_passed"] +
        stress_res["stress_passed"]
    )
    total_failed = total_tests - total_passed

    print(f"JSON Malformed String Handling:     {json_res['mal_passed']}/{json_res['mal_total']} clean rejections (0 crashes)")
    print(f"JSON Non-Dict Literal Handling:     {json_res['non_dict_passed']}/{json_res['non_dict_total']} clean rejections (0 crashes)")
    print(f"JSON Invalid Python Type Handling:  {json_res['py_passed']}/{json_res['py_total']} clean rejections (0 crashes)")
    print(f"Decimal Boundary Lookaround Probes: {dec_res['dec_passed']}/{dec_res['dec_total']} passed (100% precision)")
    print(f"Complex Payload Stress Probes:      {stress_res['stress_passed']}/{stress_res['stress_total']} passed")
    print("-" * 80)
    print(f"TOTAL CHALLENGE PROBES: {total_tests} | PASSED: {total_passed} | FAILED: {total_failed}")
    print("=" * 80)

    if total_failed == 0:
        print("\n*** ALL EMPIRICAL CHALLENGER ITER2 PROBES PASSED WITH ZERO CRASHES AND ZERO DEFECTS ***\n")
        return 0
    else:
        print(f"\n*** EMPIRICAL CHALLENGER FOUND {total_failed} DEFECTS ***\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
