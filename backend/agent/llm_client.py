import json
import logging
from typing import Any, Dict, List, Optional
import httpx
from backend.config import settings

logger = logging.getLogger("caregraph.agent.llm")

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "query_pharmacological_graph",
            "description": "Executes a parameterized Cypher traversal in Neo4j across 1-to-3 hops linking patient's active prescriptions and conditions against queried foods, OTC supplements, or new drugs.",
            "parameters": {
                "type": "object",
                "properties": {
                    "patient_id": {"type": "string", "description": "Patient identifier e.g. PT-HF-8821"},
                    "candidate_entities": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "List of drugs, foods, or supplements mentioned by patient e.g. ['Potassium Chloride', 'Spironolactone']"
                    }
                },
                "required": ["patient_id", "candidate_entities"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "search_discharge_documents",
            "description": "Queries PostgreSQL pgvector for relevant paragraphs from the patient's hospital discharge summary and OpenFDA drug warnings.",
            "parameters": {
                "type": "object",
                "properties": {
                    "patient_id": {"type": "string", "description": "Patient identifier e.g. PT-HF-8821"},
                    "semantic_query": {"type": "string", "description": "Semantic clinical search query"},
                    "top_k": {"type": "integer", "description": "Number of chunks to retrieve", "default": 4}
                },
                "required": ["patient_id", "semantic_query"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "log_patient_vital_or_symptom",
            "description": "Inserts a timestamped vital record into PostgreSQL vital_logs and evaluates clinical alert thresholds (e.g. weight gain >= 2 lbs in 24h or BP >= 160 mmHg).",
            "parameters": {
                "type": "object",
                "properties": {
                    "patient_id": {"type": "string", "description": "Patient identifier e.g. PT-HF-8821"},
                    "metric": {"type": "string", "description": "Vital metric name e.g. 'weight', 'systolic_bp', 'heart_rate'"},
                    "numeric_val": {"type": "number", "description": "Numeric reading"},
                    "notes": {"type": "string", "description": "Optional patient notes or symptoms"}
                },
                "required": ["patient_id", "metric", "numeric_val"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "manage_medication_schedule",
            "description": "Reads or writes daily medication adherence slots in care_reminders table.",
            "parameters": {
                "type": "object",
                "properties": {
                    "patient_id": {"type": "string", "description": "Patient identifier e.g. PT-HF-8821"},
                    "action": {"type": "string", "enum": ["list", "add"], "description": "Action to perform"},
                    "med_name": {"type": "string", "description": "Medication name e.g. 'Spironolactone'"},
                    "dosage": {"type": "string", "description": "Dosage e.g. '25mg'"},
                    "time_24h": {"type": "string", "description": "Time in 24h format e.g. '08:00'"}
                },
                "required": ["patient_id", "action"]
            }
        }
    }
]

class UnifiedLLMClient:
    def __init__(self):
        self.gemini_key = settings.GEMINI_API_KEY
        self.ollama_url = f"{settings.OLLAMA_BASE_URL}/chat/completions"
        self.local_model = settings.OLLAMA_ROUTER_MODEL

    def has_gemini(self) -> bool:
        if settings.USE_LOCAL_LLM_ONLY:
            return False
        return bool(self.gemini_key and "AIzaSy" in self.gemini_key and not self.gemini_key.endswith("Here"))

    async def chat_completion(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.0
    ) -> Dict[str, Any]:
        """
        Routes chat completion to Google Gemini API if key is configured,
        otherwise routes to local Ollama (qwen2.5:7b).
        """
        # If Gemini key configured, use Gemini
        if self.has_gemini():
            return await self._chat_gemini(messages, tools, temperature)
        else:
            return await self._chat_ollama(messages, tools, temperature)

    async def _chat_ollama(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.0
    ) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "model": self.local_model,
            "messages": messages,
            "temperature": temperature,
            "stream": False,
            "keep_alive": -1
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        async with httpx.AsyncClient(timeout=180.0) as client:
            resp = await client.post(self.ollama_url, json=payload)
            resp.raise_for_status()
            data = resp.json()
            choice = data["choices"][0]["message"]
            return {
                "role": choice.get("role", "assistant"),
                "content": choice.get("content", ""),
                "tool_calls": choice.get("tool_calls", [])
            }

    async def _chat_gemini(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        temperature: float = 0.0
    ) -> Dict[str, Any]:
        # Using Google Gemini REST API v1beta
        gemini_model = "gemini-2.5-flash"
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{gemini_model}:generateContent?key={self.gemini_key}"
        
        # Convert messages to Gemini format
        contents = []
        system_instruction = None
        for m in messages:
            if m["role"] == "system":
                system_instruction = {"parts": [{"text": m["content"]}]}
            elif m["role"] == "user":
                contents.append({"role": "user", "parts": [{"text": m["content"]}]})
            elif m["role"] == "assistant":
                parts = []
                if m.get("content"):
                    parts.append({"text": m["content"]})
                if m.get("tool_calls"):
                    for tc in m["tool_calls"]:
                        fn = tc.get("function", {})
                        parts.append({
                            "functionCall": {
                                "name": fn.get("name"),
                                "args": json.loads(fn.get("arguments", "{}")) if isinstance(fn.get("arguments"), str) else fn.get("arguments", {})
                            }
                        })
                contents.append({"role": "model", "parts": parts})
            elif m["role"] == "tool":
                contents.append({
                    "role": "function",
                    "parts": [{
                        "functionResponse": {
                            "name": m.get("name", "tool_result"),
                            "response": {"output": m.get("content")}
                        }
                    }]
                })

        payload: Dict[str, Any] = {
            "contents": contents,
            "generationConfig": {"temperature": temperature}
        }
        if system_instruction:
            payload["systemInstruction"] = system_instruction

        if tools:
            # Transform OpenAI tools format into Gemini functionDeclarations
            declarations = []
            for t in tools:
                fn = t["function"]
                declarations.append({
                    "name": fn["name"],
                    "description": fn["description"],
                    "parameters": fn.get("parameters", {})
                })
            payload["tools"] = [{"functionDeclarations": declarations}]

        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
            candidate = data["candidates"][0]["content"]
            parts = candidate.get("parts", [])
            
            content_text = ""
            tool_calls = []
            for idx, p in enumerate(parts):
                if "text" in p:
                    content_text += p["text"]
                if "functionCall" in p:
                    fc = p["functionCall"]
                    tool_calls.append({
                        "id": f"call_{fc['name']}_{idx}",
                        "type": "function",
                        "function": {
                            "name": fc["name"],
                            "arguments": json.dumps(fc.get("args", {}))
                        }
                    })

            return {
                "role": "assistant",
                "content": content_text,
                "tool_calls": tool_calls
            }

llm_client = UnifiedLLMClient()
