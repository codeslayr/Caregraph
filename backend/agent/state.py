from typing import Any, Dict, List, Optional
from typing_extensions import TypedDict
from backend.guardrails.schemas import GuardrailedCareResponse, RedFlagEmergencyResponse

class AgentState(TypedDict):
    patient_id: str
    user_query: str
    system_prompt: str
    intent: Optional[str]
    messages: List[Dict[str, Any]]
    iteration_count: int
    tool_history: List[str]
    citations: List[str]
    dosages_cited: List[str]
    final_response: Optional[Dict[str, Any]]
    emergency_alert: Optional[Dict[str, Any]]
    error: Optional[str]

