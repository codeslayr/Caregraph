from typing import List, Literal
from pydantic import BaseModel, Field

class GuardrailedCareResponse(BaseModel):
    clinical_explanation: str = Field(
        description="Grounded patient-facing answer"
    )
    interaction_severity: Literal["NONE", "LOW", "MODERATE", "HIGH", "CRITICAL"] = Field(
        default="NONE",
        description="Severity level of any detected pharmacological interaction"
    )
    citations: List[str] = Field(
        min_length=1,
        description="Exact chunk_id or Neo4j edge IDs supporting the clinical explanation"
    )
    dosages_cited: List[str] = Field(
        default_factory=list,
        description="Every drug + mg/mcg dosage explicitly mentioned in text"
    )
    physician_escalation_required: bool = Field(
        default=False,
        description="True if patient requires urgent clinician follow-up or dosage adjustment"
    )
    mandatory_disclaimer: str = Field(
        default="Informational care navigation only; consult your prescribing clinician.",
        description="Mandatory clinical disclaimer displayed on all outputs"
    )

class RedFlagEmergencyResponse(BaseModel):
    is_emergency: bool = True
    trigger_keyword: str
    patient_facing_alert: str
    action_required: str = "Call 911 or proceed immediately to the nearest emergency department."
    contrast_color_code: str = "#A14A3A"

