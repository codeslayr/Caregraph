"""
Synthetic Patient Clinical Hospital Discharge Summary
Modeled on authentic AHA/ACC Guidelines for Heart Failure with Reduced Ejection Fraction (HFrEF)
Patient: Eleanor Vance | Medical Record Number: PT-HF-8821
"""

PATIENT_METADATA = {
    "patient_id": "PT-HF-8821",
    "name": "Eleanor Vance",
    "age": 68,
    "gender": "Female",
    "egfr": 48.0,
    "baseline_potassium": 4.6,
    "primary_condition": "Heart Failure with Reduced Ejection Fraction (HFrEF NYHA III)",
    "discharge_date": "2026-10-24",
    "summary": "68yo female admitted for acute decompensated heart failure exacerbation, now stabilized on GDMT."
}

DISCHARGE_SUMMARY_TEXT = """
================================================================================
ST. JUDE CARDIOVASCULAR CENTER — HOSPITAL DISCHARGE SUMMARY
PATIENT NAME: Eleanor Vance
RECORD NUMBER: PT-HF-8821
DATE OF BIRTH: 1958-04-12 (Age 68) | GENDER: Female
ADMISSION DATE: 2026-10-18 | DISCHARGE DATE: 2026-10-24
ATTENDING PHYSICIAN: Dr. Marcus Vance, MD, FACC (Cardiology)
================================================================================

[SECTION: DISCHARGE DIAGNOSES]
1. Acute decompensated heart failure with reduced ejection fraction (HFrEF), Left Ventricular Ejection Fraction (LVEF) 30-35%, NYHA Class III symptoms on admission, stabilized to Class II on guideline-directed medical therapy (GDMT).
2. Chronic Kidney Disease (CKD) Stage 3a, baseline estimated GFR 48 mL/min/1.73m2, baseline serum creatinine 1.34 mg/dL.
3. Essential Hypertension, moderate-severe, longstanding.
4. Hyperlipidemia, primary, managed on statin therapy.

[SECTION: DISCHARGE MEDICATIONS]
Active discharge medications verified and electronically transmitted to outpatient pharmacy:
1. Lisinopril 20mg oral tablet — Take 1 tablet (20mg) by mouth once daily in the morning for blood pressure and heart remodeling.
2. Spironolactone 25mg oral tablet — Take 1 tablet (25mg) by mouth once daily with breakfast for aldosterone blockade and cardioprotection.
3. Metoprolol Succinate Extended-Release 50mg oral tablet — Take 1 tablet (50mg) by mouth once daily with morning meal. Do not crush or chew.
4. Furosemide (Lasix) 40mg oral tablet — Take 1 tablet (40mg) by mouth once daily every morning at 08:00 AM for fluid balance.
5. Atorvastatin 40mg oral tablet — Take 1 tablet (40mg) by mouth once daily at bedtime (21:00) for lipid lowering and plaque stabilization.

[SECTION: DIETARY RESTRICTIONS & WARNINGS]
1. Strict Sodium Restriction: Limit total dietary sodium intake to less than 2,000 mg (2.0 grams) per 24 hours. Read all food packaging labels carefully.
2. CRITICAL WARNING REGARDING SALT SUBSTITUTES: Patient is strictly contraindicated from using potassium chloride-based salt substitutes (such as NoSalt, Nu-Salt, or Lite Salt). Because the patient is concurrently prescribed Lisinopril (ACE inhibitor) and Spironolactone (potassium-sparing aldosterone receptor antagonist), exogenous potassium intake creates a life-threatening risk of severe hyperkalemia (toxic elevation of blood potassium) leading to fatal cardiac arrhythmias.
3. Grapefruit & Citrus Restriction: Do not consume grapefruit, grapefruit juice, or Seville oranges while taking Atorvastatin 40mg. Grapefruit inhibits intestinal CYP3A4 metabolism and significantly elevates blood concentrations of Atorvastatin, drastically increasing the risk of rhabdomyolysis and severe muscle breakdown.
4. Fluid Restriction: Consume no more than 1.5 to 2.0 liters of total fluid per 24 hours unless directed otherwise by the outpatient cardiology team.

[SECTION: CONTRAINDICATED MEDICATIONS & OTC ANALGESICS]
1. AVOID ALL NON-STEROIDAL ANTI-INFLAMMATORY DRUGS (NSAIDs): Patient must NOT take Ibuprofen (Advil, Motrin), Naproxen (Aleve), Celecoxib, or high-dose Aspirin for arthritis, joint pain, or headaches. NSAIDs cause renal prostaglandin inhibition, leading to acute renal vasoconstriction, precipitous reduction in eGFR, fluid retention, and dangerous blunting of Furosemide and Lisinopril efficacy.
2. Safe Analgesic Alternative: Acetaminophen (Tylenol) 325mg to 500mg up to 2,000mg maximum per day is approved for mild pain or arthritis symptoms.

[SECTION: VITAL MONITORING & DECOMPENSATION ALERTS]
1. Daily Morning Weight: Patient must weigh herself every morning immediately after first urination, before eating or drinking, wearing similar clothing.
2. Weight Gain Alert Thresholds:
   - Call the cardiology triage line immediately if weight increases by 2.0 lbs or more in a 24-hour period.
   - Seek immediate clinical evaluation if weight increases by 4.0 lbs or more in a 1-week period.
3. Blood Pressure & Heart Rate Targets: Target systolic BP 110-130 mmHg, diastolic BP 65-80 mmHg, resting heart rate 60-75 bpm.
4. Red-Flag Emergency Symptoms: If patient experiences crushing chest pain, acute shortness of breath at rest, syncope (fainting), sudden slurred speech, or systolic BP > 180 mmHg, immediately dial 911 or report to the nearest emergency department.

[SECTION: DISCHARGE LAB BASELINE]
- Serum Potassium (K+): 4.6 mEq/L (Reference: 3.5 - 5.0 mEq/L) — Normal baseline on discharge. Re-check scheduled in 10-14 days.
- Serum Sodium: 139 mEq/L
- BUN: 22 mg/dL | Serum Creatinine: 1.34 mg/dL
- Estimated Glomerular Filtration Rate (eGFR): 48 mL/min/1.73m2 (Stage 3a CKD)
- B-type Natriuretic Peptide (BNP): 420 pg/mL (down from 1,480 pg/mL on admission)
================================================================================
"""

