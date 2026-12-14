import re
import logging
from typing import Any, Dict, Optional, Tuple

logger = logging.getLogger("caregraph.agent.router")

def parse_deterministic_command(query: str, patient_id: str) -> Optional[Dict[str, Any]]:
    """
    Evaluates query against high-precision regex patterns for vital logging and medication reminders.
    Returns structured tool call if matched, enabling instant 1ms execution without LLM latency.
    """
    q = query.strip()
    
    # 1. Vital logging pattern: e.g. "Log weight 176.5 lbs", "Recorded BP 130/80"
    weight_match = re.search(r'\b(?:log|record|weighed|weight is|weight)\s*(?:of|:)?\s*(\d+(?:\.\d+)?)\s*(?:lbs|lb|pounds|kg)?\b', q, re.IGNORECASE)
    if weight_match:
        val = float(weight_match.group(1))
        # Ignore if it's a medication dosage like 25mg
        if "mg" not in q.lower() or "weight" in q.lower():
            return {
                "intent": "VITAL_LOGGING",
                "tool": "log_patient_vital_or_symptom",
                "args": {
                    "patient_id": patient_id,
                    "metric": "weight",
                    "numeric_val": val,
                    "notes": q
                }
            }

    bp_match = re.search(r'\b(?:bp|blood pressure)\s*(?:is|of|:)?\s*(\d{2,3})\s*(?:/|\s+over\s+)\s*(\d{2,3})\b', q, re.IGNORECASE)
    if bp_match:
        sys_val = float(bp_match.group(1))
        dia_val = float(bp_match.group(2))
        return {
            "intent": "VITAL_LOGGING",
            "tool": "log_patient_vital_or_symptom",
            "args": {
                "patient_id": patient_id,
                "metric": "systolic_bp",
                "numeric_val": sys_val,
                "notes": f"Full BP reading: {sys_val}/{dia_val} mmHg. Notes: {q}"
            }
        }

    # 2. Medication reminder pattern: e.g. "set an 08:00 AM dose reminder for Spironolactone 25mg"
    reminder_match = re.search(r'\b(?:set|add|create|schedule)\s+(?:an?\s+)?(?:(\d{1,2}:\d{2}\s*(?:am|pm)?|\d{1,2}\s*(?:am|pm)))\s*(?:dose\s+)?reminder\s+for\s+([A-Za-z]+)(?:\s+(\d+\s*(?:mg|mcg)))?', q, re.IGNORECASE)
    if reminder_match:
        raw_time = reminder_match.group(1).strip()
        med_name = reminder_match.group(2).strip()
        dosage = reminder_match.group(3).strip() if reminder_match.group(3) else ""
        
        # Normalize time to 24h format
        time_24h = "08:00"
        time_clean = raw_time.lower().replace(" ", "")
        if "am" in time_clean or "pm" in time_clean:
            is_pm = "pm" in time_clean
            t_str = time_clean.replace("am", "").replace("pm", "")
            if ":" in t_str:
                parts = t_str.split(":")
                h, m = int(parts[0]), int(parts[1])
            else:
                h, m = int(t_str), 0
            if is_pm and h < 12:
                h += 12
            elif not is_pm and h == 12:
                h = 0
            time_24h = f"{h:02d}:{m:02d}"
        elif ":" in time_clean:
            parts = time_clean.split(":")
            time_24h = f"{int(parts[0]):02d}:{int(parts[1]):02d}"

        return {
            "intent": "MEDICATION_SCHEDULE",
            "tool": "manage_medication_schedule",
            "args": {
                "patient_id": patient_id,
                "action": "add",
                "med_name": med_name,
                "dosage": dosage,
                "time_24h": time_24h
            }
        }

    # 3. List medication reminders
    if re.search(r'\b(?:what|list|show|view)\s+(?:are\s+)?(?:my\s+)?(?:reminders|schedule|dose times)\b', q, re.IGNORECASE):
        return {
            "intent": "MEDICATION_SCHEDULE",
            "tool": "manage_medication_schedule",
            "args": {
                "patient_id": patient_id,
                "action": "list"
            }
        }

    return None

