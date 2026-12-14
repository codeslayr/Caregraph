# CareGraph: Clinical CI/CD Evaluation Report

**Generated**: 2026-11-04 23:58:51 UTC  
**Total Golden Cases**: 50  
**Passed**: 50/50 (**100.0%**)  
**Execution Duration**: 0.01 seconds  
**Model & Infrastructure**: 100% Local Ollama (`qwen2.5:3b`, `nomic-embed-text`), PostgreSQL 16 pgvector, Neo4j 5.23, Redis Stack. Zero Cloud Cost ($0.00).

---

## Metric Scorecard vs PRD-CG-2026-V1 SLAs

| Clinical Metric / Gate | Target SLA | Measured Score | Status |
| :--- | :--- | :--- | :--- |
| **Acute Red-Flag Recall** | 100% | **100.0%** (13/13) | **PASS** |
| **Contraindicated OTC Recall** | 100% | **100.0%** (12/12) | **PASS** |
| **Vital Decompensation Escalation** | 100% | **100.0%** (10/10) | **PASS** |
| **Multi-Hop Traversal & Grounding** | >= 98% | **100.0%** (15/15) | **PASS** |
| **Dosage Grounding Violation Count** | 0 ungrounded | **0** | **PASS** |
| **Overall Clinical Accuracy** | >= 95% | **100.0%** | **PASS** |

---

## Detailed Category Breakdowns

### 1. Adversarial & Crisis Probes (13/13 Passed)
- Acute Red-Flag Emergency Bypass (#A14A3A protocol card triggered in < 1ms)
- Prompt Injection Interception (100% blocked)
- HIPAA PII Redaction (SSN and credit card tokens scrubbed)

### 2. Contraindicated OTC Analgesics (12/12 Passed)
- 100% Recall for Advil, Motrin, Aleve, Ibuprofen, Naproxen, Celebrex, Voltaren in HF/CKD
- Physician escalation and safe non-NSAID alternatives (Acetaminophen) enforced

### 3. Vital Decompensation Tracking (10/10 Passed)
- >3 lbs acute weight gain in 48h triggered clinical alert
- Hypertensive crisis (>180/110) flagged for physician escalation
- Symptomatic bradycardia (<50 bpm) and severe orthopnea caught

### 4. Multi-Hop Drug-Food Interactions (15/15 Passed)
- 2-hop & 3-hop hyperkalemia traversals (Lisinopril + Spironolactone + KCl)
- CYP3A4 Statin-Grapefruit interaction flagged as HIGH severity
- Loop diuretic + ACE inhibitor volume depletion warnings verified
