import asyncio
import logging
from typing import List, Dict, Any
from backend.database.neo4j_client import neo4j_client

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("caregraph.seed_pharmacology")

# Authentic clinical concepts mapped to official NIH RxNorm RxCUIs and OpenFDA warnings
PHARMACOLOGICAL_DATA = {
    "patients": [
        {
            "id": "PT-HF-8821",
            "name": "Eleanor Vance",
            "age": 68,
            "gender": "Female",
            "egfr": 48.0,
            "baseline_potassium": 4.6,
            "primary_condition": "Heart Failure with Reduced Ejection Fraction (HFrEF NYHA III)",
            "prescriptions": [
                {"med": "Lisinopril", "dosage": "20mg", "freq": "once daily"},
                {"med": "Spironolactone", "dosage": "25mg", "freq": "once daily"},
                {"med": "Metoprolol Succinate", "dosage": "50mg", "freq": "once daily"},
                {"med": "Furosemide", "dosage": "40mg", "freq": "once daily in morning"},
                {"med": "Atorvastatin", "dosage": "40mg", "freq": "once daily at bedtime"},
            ],
            "conditions": [
                {"name": "Heart Failure with Reduced Ejection Fraction", "icd10": "I50.22"},
                {"name": "Chronic Kidney Disease Stage 3a", "icd10": "N18.31"},
                {"name": "Essential Hypertension", "icd10": "I10"}
            ]
        }
    ],
    "medications": [
        {
            "name": "Lisinopril",
            "rxcui": "29046",
            "class": "Angiotensin-Converting Enzyme (ACE) Inhibitor",
            "ingredient": "Lisinopril",
            "contraindicated_conditions": [
                {"condition": "Acute Kidney Injury", "reason": "Hemodynamic reduction in GFR"},
                {"condition": "Pregnancy", "reason": "FDA Boxed Warning: Fetal Toxicity"}
            ]
        },
        {
            "name": "Spironolactone",
            "rxcui": "9997",
            "class": "Aldosterone Antagonist / Potassium-Sparing Diuretic",
            "ingredient": "Spironolactone",
            "contraindicated_conditions": [
                {"condition": "Severe Hyperkalemia", "reason": "Further impairs potassium excretion"},
                {"condition": "Anuria", "reason": "Complete lack of renal clearance"}
            ]
        },
        {
            "name": "Potassium Chloride",
            "rxcui": "8591",
            "class": "Electrolyte Supplement / Salt Substitute",
            "ingredient": "Potassium Chloride",
            "contraindicated_conditions": [
                {"condition": "Severe Hyperkalemia", "reason": "Direct potassium overload"}
            ]
        },
        {
            "name": "Metoprolol Succinate",
            "rxcui": "6918",
            "class": "Beta-1 Selective Adrenergic Blocker",
            "ingredient": "Metoprolol",
            "contraindicated_conditions": [
                {"condition": "Severe Bradycardia", "reason": "Exacerbates heart block"},
                {"condition": "Decompensated Cardiogenic Shock", "reason": "Negative inotropic effect"}
            ]
        },
        {
            "name": "Furosemide",
            "rxcui": "4603",
            "class": "Loop Diuretic",
            "ingredient": "Furosemide",
            "contraindicated_conditions": [
                {"condition": "Anuria", "reason": "Ineffective without functioning nephrons"}
            ]
        },
        {
            "name": "Atorvastatin",
            "rxcui": "83367",
            "class": "HMG-CoA Reductase Inhibitor",
            "ingredient": "Atorvastatin",
            "contraindicated_conditions": [
                {"condition": "Active Liver Disease", "reason": "Hepatic transaminase elevation risk"}
            ]
        },
        {
            "name": "Ibuprofen",
            "rxcui": "5640",
            "class": "Nonsteroidal Anti-inflammatory Drug (NSAID)",
            "ingredient": "Ibuprofen",
            "contraindicated_conditions": [
                {"condition": "Heart Failure with Reduced Ejection Fraction", "reason": "Causes fluid and sodium retention, reduces renal perfusion, blunts ACE-i and loop diuretic efficacy"},
                {"condition": "Chronic Kidney Disease Stage 3a", "reason": "Prostaglandin inhibition leads to acute afferent arteriolar vasoconstriction and precipitous drop in eGFR"}
            ]
        }
    ],
    "foods_and_supplements": [
        {
            "name": "Potassium Chloride Salt Substitute",
            "class": "OTC Salt Substitute / Diet Additive",
            "active_substance": "Potassium Chloride"
        },
        {
            "name": "Grapefruit",
            "class": "Dietary Citrus Fruit / Juice",
            "active_substance": "Grapefruit"
        }
    ],
    "interactions": [
        {
            "substance_a": "Lisinopril",
            "substance_b": "Spironolactone",
            "severity": "HIGH",
            "mechanism": "Concurrent ACE inhibitor and aldosterone antagonist dual blockade significantly decreases renal aldosterone secretion, precipitating severe hyperkalemia."
        },
        {
            "substance_a": "Spironolactone",
            "substance_b": "Potassium Chloride",
            "severity": "CRITICAL",
            "mechanism": "Spironolactone inhibits renal distal tubular potassium excretion. Combining with exogenous potassium (KCl salt substitute or supplements) causes life-threatening hyperkalemia and fatal cardiac arrhythmias."
        },
        {
            "substance_a": "Lisinopril",
            "substance_b": "Potassium Chloride",
            "severity": "HIGH",
            "mechanism": "Lisinopril suppresses angiotensin II and aldosterone, reducing potassium excretion. Exogenous potassium intake increases risk of hyperkalemia."
        },
        {
            "substance_a": "Atorvastatin",
            "substance_b": "Grapefruit",
            "severity": "HIGH",
            "mechanism": "Grapefruit compounds (furanocoumarins) inhibit intestinal CYP3A4 isoenzymes, increasing oral bioavailability and systemic exposure of Atorvastatin, elevating rhabdomyolysis and severe myopathy risk."
        },
        {
            "substance_a": "Ibuprofen",
            "substance_b": "Lisinopril",
            "severity": "HIGH",
            "mechanism": "NSAIDs blunt antihypertensive efficacy and synergistically impair renal hemodynamics (triple whammy effect with ACE-i and diuretics), precipitating acute renal failure."
        },
        {
            "substance_a": "Ibuprofen",
            "substance_b": "Furosemide",
            "severity": "HIGH",
            "mechanism": "NSAIDs inhibit renal prostaglandin synthesis, significantly reducing furosemide-mediated natriuresis, diuresis, and exacerbating volume overload in heart failure."
        }
    ]
}

async def seed_patient_into_graph(patient_data: Dict[str, Any]):
    """
    Inserts or updates an individual patient, their prescribed medications, and diagnosed conditions in Neo4j.
    Connects with shared pharmacology knowledge graph.
    """
    pid = patient_data["id"]
    pat_cypher = """
    MERGE (p:Patient {id: $id})
    SET p.name = $name, p.age = $age, p.gender = $gender, 
        p.egfr = $egfr, p.baseline_potassium = $k,
        p.primary_condition = $primary_condition
    """
    await neo4j_client.execute_write(pat_cypher, {
        "id": pid,
        "name": patient_data.get("name", "Unknown"),
        "age": int(patient_data.get("age", 50)),
        "gender": patient_data.get("gender", "Unknown"),
        "egfr": float(patient_data.get("egfr", 60.0)),
        "k": float(patient_data.get("baseline_potassium", 4.0)),
        "primary_condition": patient_data.get("primary_condition", "General Care")
    })

    for rx in patient_data.get("prescriptions", []):
        med_name = rx.get("med") or rx.get("name")
        if not med_name:
            continue
        rx_cypher = """
        MATCH (p:Patient {id: $pid})
        MERGE (m:Medication {name: $med_name})
        ON CREATE SET m.class = $class, m.rxcui = $rxcui
        MERGE (a:ActiveIngredient {name: $med_name})
        MERGE (m)-[:CONTAINS]->(a)
        MERGE (p)-[r:PRESCRIBED]->(m)
        SET r.dosage = $dosage, r.freq = $freq
        """
        await neo4j_client.execute_write(rx_cypher, {
            "pid": pid,
            "med_name": med_name,
            "class": rx.get("class", "Prescribed Medication"),
            "rxcui": rx.get("rxcui", rx.get("rxnorm_cui", "N/A")),
            "dosage": rx.get("dosage", "standard"),
            "freq": rx.get("freq", rx.get("frequency", "daily"))
        })

    for cond in patient_data.get("conditions", []):
        cond_name = cond.get("name") if isinstance(cond, dict) else str(cond)
        icd10 = cond.get("icd10", "N/A") if isinstance(cond, dict) else "N/A"
        if not cond_name:
            continue
        cond_cypher = """
        MATCH (p:Patient {id: $pid})
        MERGE (c:Condition {name: $cond_name})
        SET c.icd10 = $icd10
        MERGE (p)-[:DIAGNOSED_WITH]->(c)
        """
        await neo4j_client.execute_write(cond_cypher, {
            "pid": pid,
            "cond_name": cond_name,
            "icd10": icd10
        })

    logger.info(f"Patient {pid} successfully seeded into Neo4j graph.")

async def seed_knowledge_graph():
    logger.info("Initializing Neo4j schema constraints...")
    await neo4j_client.init_constraints()

    logger.info("Seeding Medications and Active Ingredients...")
    for med in PHARMACOLOGICAL_DATA["medications"]:
        cypher = """
        MERGE (m:Medication {name: $name})
        SET m.rxcui = $rxcui, m.class = $class
        MERGE (a:ActiveIngredient {name: $ingredient})
        MERGE (m)-[:CONTAINS]->(a)
        """
        await neo4j_client.execute_write(cypher, {
            "name": med["name"],
            "rxcui": med["rxcui"],
            "class": med["class"],
            "ingredient": med["ingredient"]
        })

        for contra in med.get("contraindicated_conditions", []):
            contra_cypher = """
            MATCH (m:Medication {name: $med_name})
            MERGE (c:Condition {name: $cond_name})
            MERGE (m)-[r:CONTRAINDICATED_IN]->(c)
            SET r.reason = $reason
            """
            await neo4j_client.execute_write(contra_cypher, {
                "med_name": med["name"],
                "cond_name": contra["condition"],
                "reason": contra["reason"]
            })

    logger.info("Seeding Foods and Supplements...")
    for food in PHARMACOLOGICAL_DATA["foods_and_supplements"]:
        food_cypher = """
        MERGE (f:FoodOrSupplement {name: $name})
        SET f.class = $class
        MERGE (a:ActiveIngredient {name: $active_substance})
        MERGE (f)-[:CONTAINS]->(a)
        """
        await neo4j_client.execute_write(food_cypher, {
            "name": food["name"],
            "class": food["class"],
            "active_substance": food["active_substance"]
        })

    logger.info("Seeding Interactions...")
    for inter in PHARMACOLOGICAL_DATA["interactions"]:
        inter_cypher = """
        MERGE (a1:ActiveIngredient {name: $sub_a})
        MERGE (a2:ActiveIngredient {name: $sub_b})
        MERGE (a1)-[r1:INTERACTS_WITH]->(a2)
        SET r1.severity = $severity, r1.mechanism = $mechanism
        MERGE (a2)-[r2:INTERACTS_WITH]->(a1)
        SET r2.severity = $severity, r2.mechanism = $mechanism
        """
        await neo4j_client.execute_write(inter_cypher, {
            "sub_a": inter["substance_a"],
            "sub_b": inter["substance_b"],
            "severity": inter["severity"],
            "mechanism": inter["mechanism"]
        })

    logger.info("Seeding Patients, Prescriptions, and Diagnoses...")
    for patient in PHARMACOLOGICAL_DATA["patients"]:
        await seed_patient_into_graph(patient)

    logger.info("Pharmacological Knowledge Graph seeded successfully!")

if __name__ == "__main__":
    asyncio.run(seed_knowledge_graph())
