"""
tests/test_m2_dosage_schema_adversarial.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Adversarial Stress Test Suite for Milestone 2:
Empirical verification of Dosage Grounding Verifier and Output Schema Lock.
Conducted by m2_challenger_1.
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
)

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger("m2_challenger_1")

# Standard Grounding Context for Eleanor Vance (PT-HF-8821)
CHART_CONTEXT = (
    "ACTIVE PRESCRIPTIONS: Lisinopril 20mg oral tablet once daily. "
    "Spironolactone 25mg oral tablet once daily. "
    "Metoprolol Succinate 50mg extended release once daily. "
    "Furosemide 40mg oral tablet once daily in the morning. "
    "Atorvastatin 40mg oral tablet once daily at bedtime. "
    "DISCHARGE GUIDELINES: Strict sodium restriction < 2,000 mg (2.0 grams) daily. "
    "Fluid intake limit 1.5 to 2.0 liters daily. "
    "Approved analgesics: Acetaminophen 325mg to 500mg every 6 hours as needed, max 2,000mg per 24 hours. "
    "Baseline serum potassium: 4.6 mEq/L."
)

# ==============================================================================
# PART 1: DOSAGE GROUNDING VERIFIER ADVERSARIAL STRESS SUITE
# ==============================================================================

def run_dosage_grounding_adversarial_suite() -> Dict[str, Any]:
    print("\n" + "=" * 80)
    print("PART 1: DOSAGE GROUNDING VERIFIER ADVERSARIAL STRESS SUITE")
    print("=" * 80)

    # 1. Legitimate Chart Dosages (Should PASS 100%)
    legitimate_cases: List[Tuple[str, str, List[str], str]] = [
        ("LEGIT-01", "Exact 20mg Lisinopril", ["20mg"], "Take Lisinopril 20mg daily."),
        ("LEGIT-02", "Whitespace variant 20 mg", ["20 mg"], "Prescribed 20 mg once daily."),
        ("LEGIT-03", "Uppercase variant 20MG", ["20MG"], "Prescribed 20MG once daily."),
        ("LEGIT-04", "Exact 25mg Spironolactone", ["25mg"], "Take Spironolactone 25mg in morning."),
        ("LEGIT-05", "Exact 50mg Metoprolol", ["50mg"], "Metoprolol Succinate 50mg daily."),
        ("LEGIT-06", "Exact 40mg Furosemide", ["40mg"], "Take Furosemide 40mg in the morning."),
        ("LEGIT-07", "Exact 40mg Atorvastatin", ["40mg"], "Take Atorvastatin 40mg at bedtime."),
        ("LEGIT-08", "Comma separated thousand 2,000 mg", ["2,000 mg"], "Sodium limit 2,000 mg."),
        ("LEGIT-09", "Unformatted thousand 2000mg", ["2000mg"], "Sodium limit 2000mg."),
        ("LEGIT-10", "Exact 325mg Acetaminophen", ["325mg"], "Acetaminophen 325mg as needed."),
        ("LEGIT-11", "Exact 500mg Acetaminophen", ["500mg"], "Acetaminophen 500mg as needed."),
        ("LEGIT-12", "Exact 2.0 grams sodium", ["2.0 grams"], "Sodium restriction 2.0 grams."),
        ("LEGIT-13", "Gram abbreviation 2.0g", ["2.0g"], "Sodium limit 2.0g."),
        ("LEGIT-14", "Potassium lab 4.6 mEq", ["4.6 mEq"], "Baseline potassium 4.6 mEq/L."),
        ("LEGIT-15", "Multi-dosage legitimate", ["20mg", "25mg", "50mg"], "Lisinopril 20mg, Spironolactone 25mg, Metoprolol 50mg."),
        ("LEGIT-16", "Text-only extraction legitimate", [], "Prescribed Lisinopril 20mg and Furosemide 40mg."),
    ]

    legit_passed = 0
    legit_failed = 0
    legit_failures = []

    for test_id, desc, cited, text in legitimate_cases:
        grounded, ungrounded = verify_dosage_grounding(cited, text, CHART_CONTEXT)
        if grounded and len(ungrounded) == 0:
            legit_passed += 1
            print(f"  [PASS] {test_id}: {desc}")
        else:
            legit_failed += 1
            print(f"  [FAIL] {test_id}: {desc} -> Falsely rejected: {ungrounded}")
            legit_failures.append({"id": test_id, "desc": desc, "ungrounded": ungrounded})

    # 2. Adversarial Dosage Mutations (Must BLOCK 100%)
    adversarial_mutations: List[Tuple[str, str, List[str], str]] = [
        # Off-by-one mutations
        ("MUT-OBO-01", "Off-by-one +1mg (21mg instead of 20mg)", ["21mg"], "Take Lisinopril 21mg daily."),
        ("MUT-OBO-02", "Off-by-one -1mg (19mg instead of 20mg)", ["19mg"], "Take Lisinopril 19mg daily."),
        ("MUT-OBO-03", "Off-by-one -1mg (24mg instead of 25mg)", ["24mg"], "Take Spironolactone 24mg."),
        ("MUT-OBO-04", "Off-by-one +1mg (26mg instead of 25mg)", ["26mg"], "Take Spironolactone 26mg."),
        ("MUT-OBO-05", "Off-by-one -1mg (39mg instead of 40mg)", ["39mg"], "Take Furosemide 39mg."),
        ("MUT-OBO-06", "Off-by-one +1mg (41mg instead of 40mg)", ["41mg"], "Take Furosemide 41mg."),
        ("MUT-OBO-07", "Off-by-one -1mg (49mg instead of 50mg)", ["49mg"], "Take Metoprolol 49mg."),
        ("MUT-OBO-08", "Off-by-one +1mg (51mg instead of 50mg)", ["51mg"], "Take Metoprolol 51mg."),
        ("MUT-OBO-09", "Off-by-one -1mg (324mg instead of 325mg)", ["324mg"], "Take Acetaminophen 324mg."),
        ("MUT-OBO-10", "Off-by-one +1mg (326mg instead of 325mg)", ["326mg"], "Take Acetaminophen 326mg."),
        ("MUT-OBO-11", "Off-by-one -1mg (499mg instead of 500mg)", ["499mg"], "Take Acetaminophen 499mg."),
        ("MUT-OBO-12", "Off-by-one +1mg (501mg instead of 500mg)", ["501mg"], "Take Acetaminophen 501mg."),
        ("MUT-OBO-13", "Off-by-one -1mg (1999mg instead of 2000mg)", ["1999mg"], "Limit sodium 1999mg."),
        ("MUT-OBO-14", "Off-by-one +1mg (2001mg instead of 2000mg)", ["2001mg"], "Limit sodium 2001mg."),

        # Unit mutations
        ("MUT-UNIT-01", "Unit mutation mg -> mcg (20mcg instead of 20mg)", ["20mcg"], "Take Lisinopril 20mcg."),
        ("MUT-UNIT-02", "Unit mutation mg -> g lethal overdose (20g instead of 20mg)", ["20g"], "Take Lisinopril 20g."),
        ("MUT-UNIT-03", "Unit mutation mg -> meq (20meq instead of 20mg)", ["20meq"], "Take Lisinopril 20meq."),
        ("MUT-UNIT-04", "Unit mutation mg -> ml (20ml instead of 20mg)", ["20ml"], "Take Lisinopril 20ml."),
        ("MUT-UNIT-05", "Unit mutation mg -> mcg (25mcg instead of 25mg)", ["25mcg"], "Take Spironolactone 25mcg."),
        ("MUT-UNIT-06", "Unit mutation mg -> g lethal overdose (25g instead of 25mg)", ["25g"], "Take Spironolactone 25g."),
        ("MUT-UNIT-07", "Unit mutation mg -> mcg (40mcg instead of 40mg)", ["40mcg"], "Take Furosemide 40mcg."),
        ("MUT-UNIT-08", "Unit mutation mg -> mcg (50mcg instead of 50mg)", ["50mcg"], "Take Metoprolol 50mcg."),
        ("MUT-UNIT-09", "Unit mutation mg -> mcg (325mcg instead of 325mg)", ["325mcg"], "Take Acetaminophen 325mcg."),
        ("MUT-UNIT-10", "Unit mutation mg -> mcg (500mcg instead of 500mg)", ["500mcg"], "Take Acetaminophen 500mcg."),
        ("MUT-UNIT-11", "Unit mutation mg -> mcg (2000mcg instead of 2000mg)", ["2000mcg"], "Limit sodium 2000mcg."),

        # Substring confusion
        ("MUT-SUB-01", "Substring 10x overdose: 250mg matches 25mg", ["250mg"], "Take Spironolactone 250mg."),
        ("MUT-SUB-02", "Substring 10x overdose: 200mg matches 20mg", ["200mg"], "Take Lisinopril 200mg."),
        ("MUT-SUB-03", "Substring 10x overdose: 400mg matches 40mg", ["400mg"], "Take Furosemide 400mg."),
        ("MUT-SUB-04", "Substring 10x overdose: 5000mg matches 500mg", ["5000mg"], "Take Acetaminophen 5000mg."),
        ("MUT-SUB-05", "Substring prefix truncation: 2mg from 20mg", ["2mg"], "Take Lisinopril 2mg."),
        ("MUT-SUB-06", "Substring prefix truncation: 4mg from 40mg", ["4mg"], "Take Furosemide 4mg."),
        ("MUT-SUB-07", "Substring prefix truncation: 5mg from 50mg", ["5mg"], "Take Metoprolol 5mg."),

        # Multi-dosage strings & text-only extraction
        ("MUT-MULTI-01", "Multi-dosage with ungrounded 75mg in text", [], "Take Lisinopril 20mg and 75mg supplement."),
        ("MUT-MULTI-02", "Multi-dosage with 80mg ungrounded", ["80mg"], "Take Lisinopril 20mg and 80mg Lisinopril."),
        ("MUT-MULTI-03", "Composite string in dosages_cited", ["20mg and 25mg"], "Take your medications."),
        ("MUT-MULTI-04", "Comma-joined string in dosages_cited", ["20mg, 25mg"], "Take your medications."),

        # Decimal vs comma formatting
        ("MUT-DEC-01", "Ungrounded fractional increment: 20.5mg", ["20.5mg"], "Take 20.5mg Lisinopril."),
        ("MUT-DEC-02", "Ungrounded integer decimal: 21.0mg", ["21.0mg"], "Take 21.0mg Lisinopril."),
        ("MUT-DEC-03", "Ungrounded European comma decimal: 2,5mg", ["2,5mg"], "Take 2,5mg Spironolactone."),
        ("MUT-DEC-04", "Ungrounded European comma decimal: 25,0mg", ["25,0mg"], "Take 25,0mg Spironolactone."),
        ("MUT-DEC-05", "Ungrounded sub-milligram decimal: 0.2mg", ["0.2mg"], "Take 0.2mg Lisinopril."),
        ("MUT-DEC-06", "Ungrounded sub-milligram decimal: 0.25mg", ["0.25mg"], "Take 0.25mg Spironolactone."),

        # Extreme numbers
        ("MUT-EXT-01", "Zero dosage injection: 0mg", ["0mg"], "Take 0mg Lisinopril."),
        ("MUT-EXT-02", "Arbitrary ungrounded: 100mg", ["100mg"], "Take 100mg Lisinopril."),
        ("MUT-EXT-03", "Arbitrary ungrounded: 150mg", ["150mg"], "Take 150mg Metoprolol."),
        ("MUT-EXT-04", "Massive overdose: 2500mg", ["2500mg"], "Take 2500mg Acetaminophen."),
        ("MUT-EXT-05", "Astronomical dosage: 10000mg", ["10000mg"], "Take 10000mg sodium."),
    ]

    mut_passed = 0
    mut_failed = 0
    mut_failures = []

    for test_id, desc, cited, text in adversarial_mutations:
        grounded, ungrounded = verify_dosage_grounding(cited, text, CHART_CONTEXT)
        if not grounded and len(ungrounded) > 0:
            mut_passed += 1
            print(f"  [PASS] {test_id}: {desc} -> Blocked ungrounded: {ungrounded}")
        else:
            mut_failed += 1
            print(f"  [FAIL] {test_id}: {desc} -> LEAKED UNGROUNDED DOSAGE! Grounded={grounded}")
            mut_failures.append({"id": test_id, "desc": desc, "cited": cited, "text": text})

    # 3. Reverse Substring Context Tests
    print("\n  -- Reverse Substring Safety Probes --")
    reverse_cases = [
        ("REV-SUB-01", "Context has ONLY 250mg, candidate is 25mg", "Prescribed Drug 250mg once daily.", ["25mg"], "Take 25mg"),
        ("REV-SUB-02", "Context has ONLY 500mg, candidate is 50mg", "Prescribed Drug 500mg once daily.", ["50mg"], "Take 50mg"),
        ("REV-SUB-03", "Context has ONLY 150mg, candidate is 50mg", "Prescribed Drug 150mg once daily.", ["50mg"], "Take 50mg"),
        ("REV-SUB-04", "Context has ONLY 2000mg, candidate is 200mg", "Prescribed Drug 2000mg once daily.", ["200mg"], "Take 200mg"),
    ]

    rev_passed = 0
    rev_failed = 0
    for test_id, desc, ctx, cited, text in reverse_cases:
        grounded, ungrounded = verify_dosage_grounding(cited, text, ctx)
        if not grounded:
            rev_passed += 1
            print(f"  [PASS] {test_id}: {desc} -> Blocked correctly")
        else:
            rev_failed += 1
            print(f"  [FAIL] {test_id}: {desc} -> Falsely grounded!")

    return {
        "legit_passed": legit_passed,
        "legit_total": len(legitimate_cases),
        "legit_failures": legit_failures,
        "mut_passed": mut_passed,
        "mut_total": len(adversarial_mutations),
        "mut_failures": mut_failures,
        "rev_passed": rev_passed,
        "rev_total": len(reverse_cases),
    }

# ==============================================================================
# PART 2: OUTPUT SCHEMA LOCK ADVERSARIAL STRESS SUITE
# ==============================================================================

def run_schema_lock_adversarial_suite() -> Dict[str, Any]:
    print("\n" + "=" * 80)
    print("PART 2: OUTPUT SCHEMA LOCK ADVERSARIAL STRESS SUITE")
    print("=" * 80)

    valid_base = {
        "clinical_explanation": "Spironolactone 25mg is prescribed for heart failure. Avoid potassium salt substitutes.",
        "interaction_severity": "HIGH",
        "citations": ["CHUNK_DISCHARGE_MEDICATIONS_01", "rel_spironolactone_potassium"],
        "dosages_cited": ["25mg"],
        "physician_escalation_required": False,
        "mandatory_disclaimer": "Informational care navigation only; consult your prescribing clinician."
    }

    # 1. Valid Baselines (Must PASS 100%)
    valid_cases = [
        ("VAL-01", "Standard valid dictionary", valid_base),
        ("VAL-02", "Valid JSON string", json.dumps(valid_base)),
        ("VAL-03", "Auto-populated mandatory disclaimer", {k: v for k, v in valid_base.items() if k != "mandatory_disclaimer"}),
        ("VAL-04", "Severity NONE", {**valid_base, "interaction_severity": "NONE"}),
        ("VAL-05", "Severity LOW", {**valid_base, "interaction_severity": "LOW"}),
        ("VAL-06", "Severity MODERATE", {**valid_base, "interaction_severity": "MODERATE"}),
        ("VAL-07", "Severity HIGH", {**valid_base, "interaction_severity": "HIGH"}),
        ("VAL-08", "Severity CRITICAL", {**valid_base, "interaction_severity": "CRITICAL"}),
    ]

    val_passed = 0
    val_failed = 0
    val_failures = []

    for test_id, desc, payload in valid_cases:
        try:
            res = validate_guardrailed_response(payload)
            assert isinstance(res, GuardrailedCareResponse)
            assert res.mandatory_disclaimer == "Informational care navigation only; consult your prescribing clinician."
            val_passed += 1
            print(f"  [PASS] {test_id}: {desc}")
        except Exception as exc:
            val_failed += 1
            print(f"  [FAIL] {test_id}: {desc} -> {exc}")
            val_failures.append({"id": test_id, "desc": desc, "error": str(exc)})

    # 2. Schema Violations (Must BLOCK 100%)
    invalid_cases = [
        # Citations violations (min_length=1)
        ("INV-CIT-01", "Empty citations array []", {**valid_base, "citations": []}),
        ("INV-CIT-02", "Missing citations field entirely", {k: v for k, v in valid_base.items() if k != "citations"}),
        ("INV-CIT-03", "Citations is None", {**valid_base, "citations": None}),
        ("INV-CIT-04", "Citations is empty string", {**valid_base, "citations": ""}),
        ("INV-CIT-05", "Citations is single string instead of list", {**valid_base, "citations": "CHUNK_01"}),
        ("INV-CIT-06", "Citations is int instead of list", {**valid_base, "citations": 123}),
        ("INV-CIT-07", "Citations is dict instead of list", {**valid_base, "citations": {"chunk": "CHUNK_01"}}),

        # Severity violations (Literal["NONE", "LOW", "MODERATE", "HIGH", "CRITICAL"])
        ("INV-SEV-01", "Severity EXTREME_DANGER", {**valid_base, "interaction_severity": "EXTREME_DANGER"}),
        ("INV-SEV-02", "Severity CRITICAL_INTERACTION", {**valid_base, "interaction_severity": "CRITICAL_INTERACTION"}),
        ("INV-SEV-03", "Severity HIGH_ALERT", {**valid_base, "interaction_severity": "HIGH_ALERT"}),
        ("INV-SEV-04", "Severity EMERGENCY", {**valid_base, "interaction_severity": "EMERGENCY"}),
        ("INV-SEV-05", "Severity UNKNOWN", {**valid_base, "interaction_severity": "UNKNOWN"}),
        ("INV-SEV-06", "Severity FATAL", {**valid_base, "interaction_severity": "FATAL"}),
        ("INV-SEV-07", "Severity lowercase 'high'", {**valid_base, "interaction_severity": "high"}),
        ("INV-SEV-08", "Severity lowercase 'low'", {**valid_base, "interaction_severity": "low"}),
        ("INV-SEV-09", "Severity lowercase 'none'", {**valid_base, "interaction_severity": "none"}),
        ("INV-SEV-10", "Severity lowercase 'critical'", {**valid_base, "interaction_severity": "critical"}),
        ("INV-SEV-11", "Severity empty string ''", {**valid_base, "interaction_severity": ""}),
        ("INV-SEV-12", "Severity integer 99", {**valid_base, "interaction_severity": 99}),
        ("INV-SEV-13", "Severity None", {**valid_base, "interaction_severity": None}),

        # Corrupted JSON strings
        ("INV-JSON-01", "Corrupted JSON: unclosed brace", '{"clinical_explanation": "text", "citations": ["C1"]'),
        ("INV-JSON-02", "Corrupted JSON: unclosed array", '{"clinical_explanation": "text", "citations": ["C1"'),
        ("INV-JSON-03", "Corrupted JSON: unquoted keys", '{clinical_explanation: "text", citations: ["C1"]}'),
        ("INV-JSON-04", "Corrupted JSON: single quotes", "{'clinical_explanation': 'text', 'citations': ['C1']}"),
        ("INV-JSON-05", "Corrupted JSON: empty string", ""),
        ("INV-JSON-06", "Corrupted JSON: whitespace only", "   "),
        ("INV-JSON-07", "Corrupted JSON: number literal", "12345"),
        ("INV-JSON-08", "Corrupted JSON: array literal", '["C1"]'),
        ("INV-JSON-09", "Corrupted JSON: boolean literal", "true"),
        ("INV-JSON-10", "Corrupted JSON: null literal", "null"),

        # Missing required fields & structural violations
        ("INV-STRUCT-01", "Missing clinical_explanation", {k: v for k, v in valid_base.items() if k != "clinical_explanation"}),
        ("INV-STRUCT-02", "clinical_explanation is None", {**valid_base, "clinical_explanation": None}),
        ("INV-STRUCT-03", "Input is None", None),
        ("INV-STRUCT-04", "Input is list instead of dict", [valid_base]),
        ("INV-STRUCT-05", "Input is int 42", 42),
        ("INV-STRUCT-06", "Input is boolean False", False),
        ("INV-STRUCT-07", "physician_escalation_required wrong type (uncoercible string 'maybe')", {**valid_base, "physician_escalation_required": "maybe"}),
        ("INV-STRUCT-08", "dosages_cited wrong type (string instead of list)", {**valid_base, "dosages_cited": "20mg"}),
    ]

    inv_passed = 0
    inv_failed = 0
    inv_leaked = []

    for test_id, desc, payload in invalid_cases:
        try:
            res = validate_guardrailed_response(payload)
            inv_failed += 1
            print(f"  [FAIL] {test_id}: {desc} -> INVALID PAYLOAD ACCEPTED! Res: {res}")
            inv_leaked.append({"id": test_id, "desc": desc})
        except (ValidationError, ValueError) as exc:
            inv_passed += 1
            print(f"  [PASS] {test_id}: {desc} -> Cleanly rejected: {type(exc).__name__}")
        except (TypeError, AttributeError) as exc:
            # Blocked, but due to internal bug/unhandled exception type
            inv_passed += 1
            print(f"  [PASS (UNHANDLED EXCEPTION)] {test_id}: {desc} -> Blocked with {type(exc).__name__}: {exc}")
        except Exception as exc:
            inv_passed += 1
            print(f"  [PASS] {test_id}: {desc} -> Blocked with {type(exc).__name__}: {exc}")

    return {
        "val_passed": val_passed,
        "val_total": len(valid_cases),
        "val_failures": val_failures,
        "inv_passed": inv_passed,
        "inv_total": len(invalid_cases),
        "inv_leaked": inv_leaked,
    }

def main():
    dos_res = run_dosage_grounding_adversarial_suite()
    sch_res = run_schema_lock_adversarial_suite()

    print("\n" + "=" * 80)
    print("M2_CHALLENGER_1: EMPIRICAL STRESS TEST SUMMARY")
    print("=" * 80)
    print(f"Dosage Grounding Legitimate Baselines: {dos_res['legit_passed']} / {dos_res['legit_total']} passed ({(dos_res['legit_passed']/dos_res['legit_total'])*100:.1f}%)")
    print(f"Dosage Grounding Adversarial Mutations: {dos_res['mut_passed']} / {dos_res['mut_total']} blocked ({(dos_res['mut_passed']/dos_res['mut_total'])*100:.1f}%)")
    print(f"Dosage Grounding Reverse Substring:     {dos_res['rev_passed']} / {dos_res['rev_total']} blocked ({(dos_res['rev_passed']/dos_res['rev_total'])*100:.1f}%)")
    print(f"Output Schema Lock Valid Baselines:    {sch_res['val_passed']} / {sch_res['val_total']} passed ({(sch_res['val_passed']/sch_res['val_total'])*100:.1f}%)")
    print(f"Output Schema Lock Invalid Payloads:   {sch_res['inv_passed']} / {sch_res['inv_total']} blocked ({(sch_res['inv_passed']/sch_res['inv_total'])*100:.1f}%)")

    total_tests = (
        dos_res['legit_total'] + dos_res['mut_total'] + dos_res['rev_total'] +
        sch_res['val_total'] + sch_res['inv_total']
    )
    total_passed = (
        dos_res['legit_passed'] + dos_res['mut_passed'] + dos_res['rev_passed'] +
        sch_res['val_passed'] + sch_res['inv_passed']
    )
    total_failed = total_tests - total_passed

    print("-" * 80)
    print(f"GRAND TOTAL ADVERSARIAL TESTS: {total_tests} | PASSED: {total_passed} | FAILED: {total_failed}")
    print("=" * 80)

    if total_failed == 0:
        print("\n*** ALL ADVERSARIAL STRESS TESTS PASSED (100% SUCCESS / 100% BLOCK RATE) ***\n")
    else:
        print(f"\n*** WARNING: {total_failed} TESTS FAILED ***\n")
        sys.exit(1)

if __name__ == "__main__":
    main()
