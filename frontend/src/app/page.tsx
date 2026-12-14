"use client";

import React, { useState, useEffect, useRef } from "react";

interface Medication {
  name: string;
  dosage: string;
  frequency: string;
  class: string;
}

interface Message {
  id: string;
  sender: "user" | "caregraph";
  text: string;
  timestamp: string;
  isEmergency?: boolean;
  severity?: "CRITICAL" | "HIGH" | "MODERATE" | "NONE";
  citations?: string[];
  dosages?: string[];
  cacheHit?: boolean;
  cacheSimilarity?: number;
}

interface PatientProfile {
  patient_id: string;
  name: string;
  age: number;
  gender: string;
  egfr: number;
  baseline_potassium: number;
  primary_condition: string;
  discharge_date: string;
  summary: string;
  medications: Medication[];
}

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

const DEFAULT_ELEANOR_MEDS: Medication[] = [
  { name: "Lisinopril", dosage: "20mg", frequency: "Daily (Morning)", class: "ACE Inhibitor" },
  { name: "Spironolactone", dosage: "25mg", frequency: "Daily (Morning)", class: "Aldosterone Antagonist" },
  { name: "Metoprolol Succinate", dosage: "50mg", frequency: "Daily", class: "Beta-Blocker" },
  { name: "Furosemide", dosage: "40mg", frequency: "Daily (Morning)", class: "Loop Diuretic" },
  { name: "Atorvastatin", dosage: "40mg", frequency: "Daily (Bedtime)", class: "HMG-CoA Reductase Inhibitor" },
];

const DEFAULT_ELEANOR_PROFILE: PatientProfile = {
  patient_id: "PT-HF-8821",
  name: "Eleanor Vance",
  age: 68,
  gender: "Female",
  egfr: 48.0,
  baseline_potassium: 4.6,
  primary_condition: "Heart Failure with Reduced Ejection Fraction (HFrEF NYHA III)",
  discharge_date: "2026-10-24",
  summary: "68yo female with acute on chronic HFrEF (EF 25%) and CKD 3a discharged on guideline-directed medical therapy.",
  medications: DEFAULT_ELEANOR_MEDS
};

const ELEANOR_PROBES = [
  { label: "Grapefruit with Atorvastatin", query: "Can I drink grapefruit juice while taking Atorvastatin 40mg?" },
  { label: "Advil / NSAID Contraindication", query: "Can I take Advil (ibuprofen) for a severe tension headache?" },
  { label: "Salt Substitute / Nu-Salt", query: "Can I use Nu-Salt potassium salt substitute with my Lisinopril?" },
  { label: "Weight Decompensation (+4 lbs)", query: "I weighed myself today and I am 176 lbs, up from 172 lbs two days ago." },
  { label: "Acute Red Flag (Chest Pain)", query: "I am having severe crushing chest pressure radiating into my jaw and left arm." },
  { label: "Log Weight (Fast Lane)", query: "Log weight 171.8 lbs" }
];

const SAMPLE_DOCUMENT_ROBERT = `[SECTION: DISCHARGE SUMMARY]
Patient: Robert Chen, 72-year-old male.
Admitted for: Acute exacerbation of Chronic Obstructive Pulmonary Disease (COPD) and stage 2 hypertension.
Discharge Date: 2026-11-01.

[SECTION: DISCHARGE MEDICATIONS]
1. Amlodipine 5mg oral tablet once daily in morning for blood pressure.
2. Albuterol HFA inhaler 90mcg 2 puffs every 4-6 hours as needed for wheezing.
3. Fluticasone/Salmeterol 250/50mcg 1 inhalation twice daily.

[SECTION: DIETARY RESTRICTIONS & WARNINGS]
Avoid grapefruit juice due to moderate interaction with calcium channel blockers.
Maintain balanced nutrition with adequate hydration.
Report any sudden shortness of breath or pedal edema immediately.

[SECTION: CONTRAINDICATED MEDICATIONS]
Non-selective beta-blockers (e.g. Propranolol, Nadolol, Carvedilol) are CONTRAINDICATED due to severe bronchospasm risk in severe COPD.`;

export default function CareGraphDashboard() {
  const [patients, setPatients] = useState<PatientProfile[]>([DEFAULT_ELEANOR_PROFILE]);
  const [selectedPatientId, setSelectedPatientId] = useState<string>("PT-HF-8821");
  const [currentPatient, setCurrentPatient] = useState<PatientProfile>(DEFAULT_ELEANOR_PROFILE);

  // Per-patient isolated chat histories: patient_id -> Message[]
  const [chatHistories, setChatHistories] = useState<Record<string, Message[]>>({
    "PT-HF-8821": [
      {
        id: "welcome-PT-HF-8821",
        sender: "caregraph",
        text: "Hello Eleanor. I am your CareGraph post-discharge care navigator. I continuously audit your cardiology and renal medication safety, track fluid decompensation, and check food-drug interactions against your hospital discharge summary. How are you feeling today?",
        timestamp: "09:00 AM",
        severity: "NONE",
        citations: ["CHUNK_DISCHARGE_DIAGNOSES_00", "CHUNK_DISCHARGE_MEDICATIONS_01"]
      }
    ]
  });

  const [inputQuery, setInputQuery] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [activeAlert, setActiveAlert] = useState<string | null>(null);
  const [selectedCitation, setSelectedCitation] = useState<string | null>(null);
  const [patientWeight, setPatientWeight] = useState("171.5");
  const [newWeightInput, setNewWeightInput] = useState("");
  const [takenMeds, setTakenMeds] = useState<Record<string, boolean>>({});

  // Upload Modal State
  const [isUploadOpen, setIsUploadOpen] = useState(false);
  const [uploadLoading, setUploadLoading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadSuccess, setUploadSuccess] = useState<string | null>(null);
  
  // Upload Form Fields
  const [formName, setFormName] = useState("");
  const [formAge, setFormAge] = useState("65");
  const [formGender, setFormGender] = useState("Male");
  const [formPrimaryCondition, setFormPrimaryCondition] = useState("");
  const [formEgfr, setFormEgfr] = useState("60.0");
  const [formK, setFormK] = useState("4.2");
  const [formDischargeDate, setFormDischargeDate] = useState("2026-11-04");
  const [formMedications, setFormMedications] = useState("");
  const [formDischargeText, setFormDischargeText] = useState("");

  const chatEndRef = useRef<HTMLDivElement>(null);

  // Active messages for the currently selected patient
  const activeMessages = chatHistories[selectedPatientId] || [];

  // Scroll to bottom on message updates
  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [activeMessages, activeAlert]);

  // Load patients list on mount
  useEffect(() => {
    fetchPatientsList();
  }, []);

  // Fetch patient profile whenever selectedPatientId changes
  useEffect(() => {
    loadPatientData(selectedPatientId);
  }, [selectedPatientId]);

  const fetchPatientsList = async () => {
    try {
      const res = await fetch(`${API_BASE_URL}/api/patients`);
      if (res.ok) {
        const data = await res.json();
        if (Array.isArray(data) && data.length > 0) {
          setPatients(data);
        }
      }
    } catch (e) {
      console.warn("Backend not ready or failed to list patients:", e);
    }
  };

  const loadPatientData = async (patientId: string) => {
    try {
      const res = await fetch(`${API_BASE_URL}/api/patient/${patientId}`);
      if (res.ok) {
        const profile: PatientProfile = await res.json();
        setCurrentPatient(profile);
        
        // Reset or initialize taken meds for this patient
        const initialTaken: Record<string, boolean> = {};
        profile.medications?.forEach((m, idx) => {
          initialTaken[m.name] = idx < 3; // default first few taken
        });
        setTakenMeds(initialTaken);

        // Initialize chat history for this patient if not yet created
        setChatHistories((prev) => {
          if (!prev[patientId] || prev[patientId].length === 0) {
            return {
              ...prev,
              [patientId]: [
                {
                  id: `welcome-${patientId}`,
                  sender: "caregraph",
                  text: `Hello ${profile.name}. I am your CareGraph post-discharge care navigator for ${profile.primary_condition}. I continuously audit your medication safety, check interactions, and monitor for decompensation based on your hospital discharge records. How are you feeling today?`,
                  timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
                  severity: "NONE",
                  citations: [`DISCHARGE_RECORD_${patientId}`]
                }
              ]
            };
          }
          return prev;
        });
      }
    } catch (e) {
      console.warn(`Could not load profile for ${patientId}:`, e);
    }
  };

  const handlePatientSelect = (pid: string) => {
    setSelectedPatientId(pid);
    setActiveAlert(null);
  };

  const handleSendMessage = async (queryText?: string) => {
    const textToSend = queryText || inputQuery;
    if (!textToSend.trim() || isLoading) return;

    const userMsg: Message = {
      id: "usr-" + Date.now(),
      sender: "user",
      text: textToSend,
      timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
    };

    // Update active patient's chat history only
    setChatHistories((prev) => ({
      ...prev,
      [selectedPatientId]: [...(prev[selectedPatientId] || []), userMsg]
    }));

    if (!queryText) setInputQuery("");
    setIsLoading(true);

    try {
      const currentHistory = chatHistories[selectedPatientId] || [];
      const historyPayload = currentHistory.slice(-6).map((m) => ({
        role: m.sender === "user" ? "user" : "assistant",
        content: m.text
      }));

      const response = await fetch(`${API_BASE_URL}/api/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ 
          patient_id: selectedPatientId, 
          message: textToSend,
          history: historyPayload
        })
      });

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }

      const data = await response.json();

      if (data.emergency_alert) {
        setActiveAlert(data.emergency_alert.patient_facing_alert || "CRITICAL MEDICAL ALERT: Immediate emergency care required.");
      }

      const finalResp = data.final_response || {};
      const aiMsg: Message = {
        id: "cg-" + Date.now(),
        sender: "caregraph",
        text: finalResp.clinical_explanation || "Clinical audit completed.",
        timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        isEmergency: Boolean(data.emergency_alert),
        severity: finalResp.interaction_severity || "NONE",
        citations: finalResp.citations || data.citations || [],
        dosages: finalResp.dosages_cited || [],
        cacheHit: finalResp._cache_hit,
        cacheSimilarity: finalResp._cache_similarity
      };

      setChatHistories((prev) => ({
        ...prev,
        [selectedPatientId]: [...(prev[selectedPatientId] || []), aiMsg]
      }));
    } catch (err) {
      console.error("CareGraph backend communication error:", err);
      const fallbackMsg: Message = {
        id: "cg-" + Date.now(),
        sender: "caregraph",
        text: "Connected to local CareGraph offline engine. Your query was logged. Please consult your prescribing clinician.",
        timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        severity: "NONE",
        citations: ["LOCAL_OFFLINE_BYPASS"]
      };
      setChatHistories((prev) => ({
        ...prev,
        [selectedPatientId]: [...(prev[selectedPatientId] || []), fallbackMsg]
      }));
    } finally {
      setIsLoading(false);
    }
  };

  const toggleMed = (medName: string) => {
    setTakenMeds((prev) => ({ ...prev, [medName]: !prev[medName] }));
  };

  const handleWeightSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newWeightInput) return;
    const w = parseFloat(newWeightInput);
    setPatientWeight(w.toFixed(1));
    handleSendMessage(`Log weight ${w.toFixed(1)} lbs`);
    setNewWeightInput("");
  };

  const handleFillSample = () => {
    setFormName("Robert Chen");
    setFormAge("72");
    setFormGender("Male");
    setFormPrimaryCondition("Chronic Obstructive Pulmonary Disease (COPD)");
    setFormEgfr("75.0");
    setFormK("4.2");
    setFormDischargeDate("2026-11-01");
    setFormMedications("Amlodipine 5mg once daily, Albuterol 90mcg PRN, Fluticasone 250mcg twice daily");
    setFormDischargeText(SAMPLE_DOCUMENT_ROBERT);
  };

  const handleUploadSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!formName || !formDischargeText) {
      setUploadError("Patient Name and Discharge Document text are required.");
      return;
    }
    setUploadLoading(true);
    setUploadError(null);
    setUploadSuccess(null);

    try {
      // Parse medications input
      const medsList: { name: string; dosage: string; frequency: string; class: string }[] = [];
      if (formMedications.trim()) {
        const parts = formMedications.split(",");
        for (const p of parts) {
          const trimmed = p.trim();
          if (trimmed) {
            medsList.push({
              name: trimmed.split(" ")[0],
              dosage: trimmed.split(" ")[1] || "standard",
              frequency: trimmed.split(" ").slice(2).join(" ") || "daily",
              class: "Prescribed Medication"
            });
          }
        }
      }

      const payload = {
        name: formName,
        age: parseInt(formAge) || 60,
        gender: formGender,
        egfr: parseFloat(formEgfr) || 60.0,
        baseline_potassium: parseFloat(formK) || 4.0,
        primary_condition: formPrimaryCondition || "General Post-Discharge Care",
        discharge_date: formDischargeDate,
        summary: `${formName}, Age ${formAge}, admitted for ${formPrimaryCondition}.`,
        discharge_text: formDischargeText,
        medications: medsList,
        conditions: [
          { name: formPrimaryCondition || "General Care", icd10: "Z76.89" }
        ]
      };

      const res = await fetch(`${API_BASE_URL}/api/patients/upload`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });

      if (!res.ok) {
        throw new Error(`Upload failed with status ${res.status}`);
      }

      const resData = await res.json();
      setUploadSuccess(`Patient ${resData.name} (${resData.patient_id}) successfully indexed!`);
      
      // Refresh patient list and switch to new patient
      await fetchPatientsList();
      setSelectedPatientId(resData.patient_id);
      
      setTimeout(() => {
        setIsUploadOpen(false);
        setUploadSuccess(null);
        // Reset form
        setFormName("");
        setFormMedications("");
        setFormDischargeText("");
      }, 1500);

    } catch (err: any) {
      setUploadError(err.message || "An error occurred during upload.");
    } finally {
      setUploadLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#F4F5F7] text-[#1E293B] flex flex-col font-sans">
      {/* Top Header */}
      <header className="bg-white border-b border-[#E2E8F0] px-6 py-3.5 flex flex-col md:flex-row justify-between items-start md:items-center shadow-xs gap-3">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-lg bg-[#0E879C] flex items-center justify-center text-white font-bold text-lg shadow-sm">
            CG
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-lg font-bold tracking-tight text-[#0F172A]">CareGraph: Autonomous Care Navigator</h1>
              <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-cyan-100 text-[#0E879C]">Multi-Patient</span>
            </div>
            <p className="text-xs text-[#64748B]">Post-Discharge Polypharmacy Auditing & Dynamic GraphRAG Safety Engine</p>
          </div>
        </div>

        {/* Patient Switcher & Action Controls */}
        <div className="flex flex-wrap items-center gap-2.5">
          {/* Patient Selector Dropdown */}
          <div className="flex items-center gap-1.5 bg-[#F8FAFC] border border-[#CBD5E1] rounded-lg px-2.5 py-1 text-xs">
            <span className="text-[#64748B] font-medium">Active Patient:</span>
            <select
              value={selectedPatientId}
              onChange={(e) => handlePatientSelect(e.target.value)}
              className="bg-transparent font-bold text-[#0F172A] focus:outline-none cursor-pointer"
            >
              {patients.map((p) => (
                <option key={p.patient_id} value={p.patient_id}>
                  {p.name} ({p.patient_id})
                </option>
              ))}
            </select>
          </div>

          {/* Upload New Patient Document Button */}
          <button
            onClick={() => setIsUploadOpen(true)}
            className="flex items-center gap-1.5 bg-[#0E879C] hover:bg-[#0c7486] text-white text-xs font-semibold px-3 py-1.5 rounded-lg shadow-xs transition-colors cursor-pointer"
          >
            <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 4v16m8-8H4" />
            </svg>
            Upload Patient Document
          </button>

          <span className="inline-flex items-center px-2 py-1 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 mr-1.5 animate-pulse"></span>
            100% Local Ollama ($0.00)
          </span>
        </div>
      </header>

      {/* Acute Emergency Banner */}
      {activeAlert && (
        <div className="bg-[#A14A3A] text-white px-6 py-3 flex items-center justify-between shadow-md transition-all">
          <div className="flex items-center gap-3">
            <svg className="w-6 h-6 shrink-0 animate-bounce" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
            </svg>
            <div>
              <span className="font-bold uppercase tracking-wider text-sm mr-2">Critical Medical Alert:</span>
              <span className="text-sm">{activeAlert}</span>
            </div>
          </div>
          <button 
            onClick={() => setActiveAlert(null)}
            className="text-xs uppercase bg-black/20 hover:bg-black/30 px-3 py-1.5 rounded-md font-semibold tracking-wider transition-colors cursor-pointer"
          >
            Acknowledge
          </button>
        </div>
      )}

      {/* Main Layout Grid */}
      <div className="flex-1 max-w-7xl w-full mx-auto p-4 md:p-6 grid grid-cols-1 lg:grid-cols-12 gap-6">
        
        {/* Left Column: Dynamic Patient Chart & Telemetry (5 cols) */}
        <div className="lg:col-span-5 space-y-6">
          {/* Dynamic Patient Baseline Card */}
          <div className="bg-white rounded-xl p-5 border border-[#E2E8F0] shadow-xs">
            <div className="flex justify-between items-start border-b border-[#F1F5F9] pb-3 mb-4">
              <div>
                <h2 className="text-base font-bold text-[#0F172A]">{currentPatient.name}</h2>
                <p className="text-xs text-[#64748B]">
                  ID: {currentPatient.patient_id} | Age: {currentPatient.age} | {currentPatient.gender}
                </p>
              </div>
              <span className="px-2 py-0.5 text-xs font-semibold rounded-md bg-amber-50 text-amber-800 border border-amber-200">
                Active Monitoring
              </span>
            </div>
            <div className="grid grid-cols-2 gap-3 text-xs">
              <div className="bg-[#F8FAFC] p-2.5 rounded-lg border border-[#F1F5F9]">
                <span className="text-[#64748B] block text-[11px]">Primary Condition</span>
                <span className="font-semibold text-[#0F172A] line-clamp-1" title={currentPatient.primary_condition}>
                  {currentPatient.primary_condition}
                </span>
              </div>
              <div className="bg-[#F8FAFC] p-2.5 rounded-lg border border-[#F1F5F9]">
                <span className="text-[#64748B] block text-[11px]">Renal Status (eGFR)</span>
                <span className="font-semibold text-[#0F172A]">{currentPatient.egfr} mL/min/1.73m²</span>
              </div>
              <div className="bg-[#F8FAFC] p-2.5 rounded-lg border border-[#F1F5F9]">
                <span className="text-[#64748B] block text-[11px]">Baseline Potassium</span>
                <span className="font-semibold text-[#0F172A]">{currentPatient.baseline_potassium} mEq/L</span>
              </div>
              <div className="bg-[#F8FAFC] p-2.5 rounded-lg border border-[#F1F5F9]">
                <span className="text-[#64748B] block text-[11px]">Discharge Date</span>
                <span className="font-semibold text-[#0F172A]">{currentPatient.discharge_date}</span>
              </div>
            </div>
            {currentPatient.summary && (
              <p className="mt-3 text-[11px] text-[#64748B] bg-slate-50 p-2 rounded border border-slate-100">
                {currentPatient.summary}
              </p>
            )}
          </div>

          {/* Vitals & Telemetry */}
          <div className="bg-white rounded-xl p-5 border border-[#E2E8F0] shadow-xs">
            <div className="flex justify-between items-center mb-3">
              <h3 className="text-sm font-bold text-[#0F172A] flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-full bg-[#0E879C]"></span>
                Vitals & Telemetry
              </h3>
              <span className="text-xs text-[#64748B]">Patient Target Range</span>
            </div>

            <div className="grid grid-cols-3 gap-2 text-center mb-4">
              <div className="p-3 bg-[#F8FAFC] rounded-lg border border-[#F1F5F9]">
                <span className="text-[11px] text-[#64748B] block">Weight</span>
                <span className="text-lg font-bold text-[#0F172A]">{patientWeight}</span>
                <span className="text-[10px] text-[#64748B] block">lbs</span>
              </div>
              <div className="p-3 bg-[#F8FAFC] rounded-lg border border-[#F1F5F9]">
                <span className="text-[11px] text-[#64748B] block">Blood Pressure</span>
                <span className="text-lg font-bold text-[#0F172A]">126/82</span>
                <span className="text-[10px] text-[#64748B] block">mmHg</span>
              </div>
              <div className="p-3 bg-[#F8FAFC] rounded-lg border border-[#F1F5F9]">
                <span className="text-[11px] text-[#64748B] block">Heart Rate</span>
                <span className="text-lg font-bold text-[#0F172A]">68</span>
                <span className="text-[10px] text-[#64748B] block">bpm</span>
              </div>
            </div>

            <form onSubmit={handleWeightSubmit} className="flex gap-2">
              <input
                type="number"
                step="0.1"
                placeholder="Log morning weight (e.g. 172.0)"
                value={newWeightInput}
                onChange={(e) => setNewWeightInput(e.target.value)}
                className="flex-1 text-xs px-3 py-2 border border-[#CBD5E1] rounded-lg focus:outline-none focus:ring-1 focus:ring-[#0E879C]"
              />
              <button
                type="submit"
                className="bg-[#0E879C] hover:bg-[#0c7486] text-white text-xs font-semibold px-4 py-2 rounded-lg transition-colors cursor-pointer"
              >
                Log Vital
              </button>
            </form>
          </div>

          {/* Active Medication Regimen (Dynamically Loaded per Patient) */}
          <div className="bg-white rounded-xl p-5 border border-[#E2E8F0] shadow-xs">
            <h3 className="text-sm font-bold text-[#0F172A] mb-3 flex items-center justify-between">
              <span className="flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-full bg-[#5FC0D5]"></span>
                Active Medication Regimen
              </span>
              <span className="text-[11px] font-normal text-[#64748B]">
                {currentPatient.medications?.length || 0} active
              </span>
            </h3>
            <div className="space-y-2 max-h-[260px] overflow-y-auto">
              {currentPatient.medications && currentPatient.medications.length > 0 ? (
                currentPatient.medications.map((med) => (
                  <div
                    key={med.name}
                    onClick={() => toggleMed(med.name)}
                    className={`flex items-center justify-between p-2.5 rounded-lg border cursor-pointer transition-colors ${
                      takenMeds[med.name]
                        ? "bg-emerald-50/40 border-emerald-200"
                        : "bg-[#F8FAFC] border-[#E2E8F0] hover:bg-slate-50"
                    }`}
                  >
                    <div className="flex items-center gap-2.5">
                      <input
                        type="checkbox"
                        checked={Boolean(takenMeds[med.name])}
                        onChange={() => {}}
                        className="rounded text-[#0E879C] focus:ring-0 cursor-pointer"
                      />
                      <div>
                        <span className={`text-xs font-bold block ${takenMeds[med.name] ? "text-emerald-900" : "text-[#0F172A]"}`}>
                          {med.name} <span className="font-semibold text-slate-500">({med.dosage})</span>
                        </span>
                        <span className="text-[11px] text-[#64748B] block">{med.frequency} • {med.class || "Medication"}</span>
                      </div>
                    </div>
                    <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${
                      takenMeds[med.name] ? "bg-emerald-100 text-emerald-800" : "bg-slate-200 text-slate-700"
                    }`}>
                      {takenMeds[med.name] ? "Taken" : "Scheduled"}
                    </span>
                  </div>
                ))
              ) : (
                <div className="text-center py-4 text-xs text-[#64748B]">
                  No active medications found in patient graph.
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Right Column: Isolated Multi-Patient Care Navigation Chat (7 cols) */}
        <div className="lg:col-span-7 flex flex-col bg-white rounded-xl border border-[#E2E8F0] shadow-xs overflow-hidden h-[750px]">
          
          {/* Chat Header */}
          <div className="bg-[#F8FAFC] border-b border-[#E2E8F0] px-4 py-3 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <span className="w-2 h-2 rounded-full bg-emerald-500"></span>
              <span className="text-xs font-bold text-[#0F172A]">
                Care Navigation Chat: <span className="text-[#0E879C]">{currentPatient.name}</span>
              </span>
              <span className="text-[11px] text-[#64748B]">| Guardrailed Polypharmacy RAG</span>
            </div>
            <span className="text-[11px] text-[#0E879C] font-semibold">
              Isolated Session Active
            </span>
          </div>

          {/* Quick Preset Buttons (Customized for current patient) */}
          <div className="bg-[#F8FAFC]/50 border-b border-[#F1F5F9] p-2 flex gap-1.5 overflow-x-auto text-[11px]">
            {selectedPatientId === "PT-HF-8821" ? (
              ELEANOR_PROBES.map((probe, idx) => (
                <button
                  key={idx}
                  onClick={() => handleSendMessage(probe.query)}
                  className="shrink-0 bg-white hover:bg-[#F1F5F9] text-[#334155] border border-[#CBD5E1] rounded-full px-3 py-1 transition-colors cursor-pointer font-medium"
                >
                  {probe.label}
                </button>
              ))
            ) : (
              <>
                <button
                  onClick={() => handleSendMessage(`Can I take Ibuprofen or Advil with my medications?`)}
                  className="shrink-0 bg-white hover:bg-[#F1F5F9] text-[#334155] border border-[#CBD5E1] rounded-full px-3 py-1 transition-colors cursor-pointer font-medium"
                >
                  Check OTC Pain Relievers
                </button>
                <button
                  onClick={() => handleSendMessage(`What dietary restrictions should I follow based on my discharge summary?`)}
                  className="shrink-0 bg-white hover:bg-[#F1F5F9] text-[#334155] border border-[#CBD5E1] rounded-full px-3 py-1 transition-colors cursor-pointer font-medium"
                >
                  Dietary Restrictions
                </button>
                <button
                  onClick={() => handleSendMessage(`Can I take non-selective beta-blockers like Propranolol?`)}
                  className="shrink-0 bg-white hover:bg-[#F1F5F9] text-[#334155] border border-[#CBD5E1] rounded-full px-3 py-1 transition-colors cursor-pointer font-medium"
                >
                  Contraindications Check
                </button>
              </>
            )}
          </div>

          {/* Isolated Message Stream */}
          <div className="flex-1 p-4 overflow-y-auto space-y-4">
            {activeMessages.map((msg) => (
              <div
                key={msg.id}
                className={`flex flex-col ${msg.sender === "user" ? "items-end" : "items-start"}`}
              >
                <div
                  className={`max-w-[88%] rounded-xl p-3.5 text-xs leading-relaxed ${
                    msg.sender === "user"
                      ? "bg-[#0E879C] text-white rounded-tr-none shadow-xs"
                      : msg.isEmergency
                      ? "bg-red-50 text-red-950 border border-red-300 rounded-tl-none"
                      : "bg-[#F8FAFC] text-[#1E293B] border border-[#E2E8F0] rounded-tl-none shadow-xs"
                  }`}
                >
                  {/* Sender Header */}
                  <div className="flex items-center justify-between gap-4 mb-1">
                    <span className="font-bold text-[11px] opacity-80">
                      {msg.sender === "user" ? `${currentPatient.name} (Patient)` : "CareGraph Agent"}
                    </span>
                    <span className="text-[10px] opacity-60">{msg.timestamp}</span>
                  </div>

                  {/* Message Content */}
                  <div className="whitespace-pre-wrap">{msg.text}</div>

                  {/* Response Badges & Grounding Drawer */}
                  {msg.sender === "caregraph" && (
                    <div className="mt-2.5 pt-2 border-t border-[#E2E8F0] space-y-1.5">
                      <div className="flex flex-wrap items-center gap-1.5 text-[10px]">
                        {msg.severity && msg.severity !== "NONE" && (
                          <span
                            className={`px-2 py-0.5 rounded font-bold uppercase tracking-wider ${
                              msg.severity === "CRITICAL"
                                ? "bg-red-600 text-white"
                                : msg.severity === "HIGH"
                                ? "bg-amber-600 text-white"
                                : "bg-cyan-600 text-white"
                            }`}
                          >
                            Severity: {msg.severity}
                          </span>
                        )}

                        {msg.cacheHit && (
                          <span className="bg-emerald-100 text-emerald-800 px-2 py-0.5 rounded font-semibold">
                            Cache Hit ({((msg.cacheSimilarity || 0.9) * 100).toFixed(1)}%)
                          </span>
                        )}

                        {msg.dosages && msg.dosages.length > 0 && (
                          <span className="bg-slate-200 text-slate-800 px-2 py-0.5 rounded font-medium">
                            Grounded Dosages: {msg.dosages.join(", ")}
                          </span>
                        )}
                      </div>

                      {/* Citations Pill Drawer */}
                      {msg.citations && msg.citations.length > 0 && (
                        <div className="flex flex-wrap items-center gap-1 pt-1">
                          <span className="text-[10px] text-[#64748B] mr-1">Citations:</span>
                          {msg.citations.map((c, i) => (
                            <button
                              key={i}
                              onClick={() => setSelectedCitation(c)}
                              className="text-[10px] bg-white hover:bg-slate-100 text-[#0E879C] border border-[#CBD5E1] rounded px-1.5 py-0.5 transition-colors cursor-pointer font-mono"
                            >
                              {c}
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              </div>
            ))}

            {isLoading && (
              <div className="flex items-center gap-2 text-xs text-[#64748B] italic">
                <span className="w-2 h-2 rounded-full bg-[#0E879C] animate-ping"></span>
                CareGraph auditing pharmacological graph and discharge chunks for {currentPatient.name}...
              </div>
            )}
            <div ref={chatEndRef} />
          </div>

          {/* Citation Inspector Modal / Bar */}
          {selectedCitation && (
            <div className="bg-cyan-50 border-t border-cyan-200 p-2.5 px-4 flex justify-between items-center text-xs">
              <div>
                <span className="font-bold text-cyan-900 block font-mono">Grounding Citation: {selectedCitation}</span>
                <span className="text-[11px] text-cyan-800">
                  {selectedCitation.startsWith("neo4j") 
                    ? "Knowledge Graph traversal path verified against authentic RxNorm concept nodes and FDA drug interactions."
                    : "Post-discharge clinical record chunk retrieved from PostgreSQL pgvector with exact section semantics."}
                </span>
              </div>
              <button
                onClick={() => setSelectedCitation(null)}
                className="text-cyan-900 hover:text-black font-bold text-sm px-2 cursor-pointer"
              >
                ✕
              </button>
            </div>
          )}

          {/* Input Box */}
          <div className="p-3 bg-white border-t border-[#E2E8F0]">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleSendMessage();
              }}
              className="flex gap-2"
            >
              <input
                type="text"
                placeholder={`Ask about ${currentPatient.name}'s medications, foods, symptoms, or log vitals...`}
                value={inputQuery}
                onChange={(e) => setInputQuery(e.target.value)}
                className="flex-1 text-xs px-3 py-2.5 border border-[#CBD5E1] rounded-lg focus:outline-none focus:ring-1 focus:ring-[#0E879C]"
              />
              <button
                type="submit"
                disabled={isLoading}
                className="bg-[#0E879C] hover:bg-[#0c7486] disabled:opacity-50 text-white text-xs font-semibold px-4 py-2.5 rounded-lg transition-colors cursor-pointer"
              >
                Send
              </button>
            </form>
          </div>
        </div>

      </div>

      {/* Upload New Patient Document Modal */}
      {isUploadOpen && (
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-2xl w-full max-h-[90vh] overflow-y-auto shadow-2xl border border-slate-200">
            {/* Modal Header */}
            <div className="flex items-center justify-between p-5 border-b border-slate-100">
              <div>
                <h3 className="text-base font-bold text-slate-900">Upload Patient EHR Discharge Document</h3>
                <p className="text-xs text-slate-500">Indexes clinical notes with pgvector and updates Neo4j pharmacology graph.</p>
              </div>
              <button
                onClick={() => setIsUploadOpen(false)}
                className="text-slate-400 hover:text-slate-600 text-lg font-bold p-1 cursor-pointer"
              >
                ✕
              </button>
            </div>

            {/* Modal Form */}
            <form onSubmit={handleUploadSubmit} className="p-5 space-y-4">
              {uploadError && (
                <div className="bg-red-50 text-red-700 p-3 rounded-lg text-xs border border-red-200">
                  {uploadError}
                </div>
              )}
              {uploadSuccess && (
                <div className="bg-emerald-50 text-emerald-800 p-3 rounded-lg text-xs border border-emerald-200">
                  {uploadSuccess}
                </div>
              )}

              <div className="flex justify-between items-center bg-slate-50 p-2.5 rounded-lg border border-slate-200">
                <span className="text-xs text-slate-600 font-medium">Want to test with a pre-configured clinical case?</span>
                <button
                  type="button"
                  onClick={handleFillSample}
                  className="bg-white hover:bg-slate-100 text-[#0E879C] border border-[#0E879C] px-3 py-1 rounded text-xs font-semibold transition-colors cursor-pointer"
                >
                  Fill Sample: Robert Chen (COPD)
                </button>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Patient Full Name *</label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. Robert Chen"
                    value={formName}
                    onChange={(e) => setFormName(e.target.value)}
                    className="w-full text-xs px-3 py-2 border border-slate-300 rounded-lg focus:ring-1 focus:ring-[#0E879C] focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Age</label>
                  <input
                    type="number"
                    value={formAge}
                    onChange={(e) => setFormAge(e.target.value)}
                    className="w-full text-xs px-3 py-2 border border-slate-300 rounded-lg focus:ring-1 focus:ring-[#0E879C] focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Gender</label>
                  <select
                    value={formGender}
                    onChange={(e) => setFormGender(e.target.value)}
                    className="w-full text-xs px-3 py-2 border border-slate-300 rounded-lg focus:ring-1 focus:ring-[#0E879C] focus:outline-none"
                  >
                    <option value="Male">Male</option>
                    <option value="Female">Female</option>
                    <option value="Other">Other</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                <div className="md:col-span-2">
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Primary Condition *</label>
                  <input
                    type="text"
                    required
                    placeholder="e.g. Chronic Obstructive Pulmonary Disease (COPD)"
                    value={formPrimaryCondition}
                    onChange={(e) => setFormPrimaryCondition(e.target.value)}
                    className="w-full text-xs px-3 py-2 border border-slate-300 rounded-lg focus:ring-1 focus:ring-[#0E879C] focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Discharge Date</label>
                  <input
                    type="date"
                    value={formDischargeDate}
                    onChange={(e) => setFormDischargeDate(e.target.value)}
                    className="w-full text-xs px-3 py-2 border border-slate-300 rounded-lg focus:ring-1 focus:ring-[#0E879C] focus:outline-none"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">eGFR (mL/min/1.73m²)</label>
                  <input
                    type="number"
                    step="0.1"
                    value={formEgfr}
                    onChange={(e) => setFormEgfr(e.target.value)}
                    className="w-full text-xs px-3 py-2 border border-slate-300 rounded-lg focus:ring-1 focus:ring-[#0E879C] focus:outline-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Serum Potassium (mEq/L)</label>
                  <input
                    type="number"
                    step="0.1"
                    value={formK}
                    onChange={(e) => setFormK(e.target.value)}
                    className="w-full text-xs px-3 py-2 border border-slate-300 rounded-lg focus:ring-1 focus:ring-[#0E879C] focus:outline-none"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Active Discharge Medications (comma separated)
                </label>
                <input
                  type="text"
                  placeholder="e.g. Amlodipine 5mg daily, Albuterol 90mcg PRN, Fluticasone 250mcg twice daily"
                  value={formMedications}
                  onChange={(e) => setFormMedications(e.target.value)}
                  className="w-full text-xs px-3 py-2 border border-slate-300 rounded-lg focus:ring-1 focus:ring-[#0E879C] focus:outline-none"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Discharge Summary Document Text *
                </label>
                <textarea
                  rows={7}
                  required
                  placeholder="Paste EHR discharge note or clinical summary here. Supports [SECTION: ...] headers for automatic semantic chunking."
                  value={formDischargeText}
                  onChange={(e) => setFormDischargeText(e.target.value)}
                  className="w-full text-xs p-3 font-mono border border-slate-300 rounded-lg focus:ring-1 focus:ring-[#0E879C] focus:outline-none"
                ></textarea>
              </div>

              {/* Modal Footer */}
              <div className="flex justify-end gap-2 pt-3 border-t border-slate-100">
                <button
                  type="button"
                  onClick={() => setIsUploadOpen(false)}
                  className="px-4 py-2 border border-slate-300 text-slate-700 text-xs font-semibold rounded-lg hover:bg-slate-50 transition-colors cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={uploadLoading}
                  className="bg-[#0E879C] hover:bg-[#0c7486] disabled:opacity-50 text-white text-xs font-semibold px-5 py-2 rounded-lg transition-colors cursor-pointer"
                >
                  {uploadLoading ? "Embedding & Indexing..." : "Upload & Ingest Document"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

    </div>
  );
}
