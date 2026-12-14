import asyncio
import json
import logging
import re
from typing import Any, Dict, List, Literal, Tuple
from langgraph.graph import StateGraph, END
from backend.agent.state import AgentState
from backend.agent.router import parse_deterministic_command
from backend.agent.tools import (
    query_pharmacological_graph,
    search_discharge_documents,
    log_patient_vital_or_symptom,
    manage_medication_schedule
)
from backend.agent.llm_client import llm_client, TOOL_DEFINITIONS
from backend.guardrails.schemas import GuardrailedCareResponse
from backend.guardrails.input_firewall import scan_acute_red_flags, scrub_pii
from backend.guardrails.output_firewall import (
    validate_guardrailed_response,
    verify_dosage_grounding,
    check_medication_cessation_policy,
    RE_DOSAGE_EXTRACTION,
)
from backend.database.redis_cache import redis_semantic_cache
from backend.agent.prompt_builder import get_patient_medication_names

logger = logging.getLogger("caregraph.agent.graph")

# ==============================================================================
# Generic topic detection keywords — these are universal across all patients.
# They don't reference any patient-specific data.
# ==============================================================================
FOOD_KEYWORDS = [
    "fruit", "fruits", "food", "eat", "diet", "banana", "orange", "kiwi",
    "grapefruit", "lemon", "citrus", "pomelo", "juice", "berry", "berries",
    "grape", "apple", "burger", "burgers", "fast food", "sandwich", "patty",
    "meat", "restaurant", "takeout", "fries", "pizza", "meal", "snack",
    "sodium", "consume", "can i have", "can i eat", "salt", "nu-salt",
    "nosalt", "substitute", "potassium", "kcl", "electrolyte", "drink"
]

PAIN_KEYWORDS = [
    "pain", "headache", "advil", "motrin", "ibuprofen", "aleve", "naproxen",
    "tylenol", "aspirin", "arthritis", "analgesic", "sore", "ache",
    "acetaminophen", "nsaid"
]

# OTC entities that may interact with patient meds — these are universal drug names
OTC_PAIN_ENTITIES = ["Ibuprofen", "Naproxen", "Aspirin", "Acetaminophen"]
FOOD_ENTITIES = ["Grapefruit", "Orange", "Banana", "Kiwi", "Lemon", "Potassium Chloride"]

def classify_intent(query: str) -> str:
    q = query.lower()
    if re.search(r'\b(weight|lbs|systolic|diastolic|bp|blood pressure|heart rate|pulse|bpm)\b', q) and re.search(r'\b(log|record|weigh|measured|is)\b', q):
        return "VITAL_LOGGING"
    if re.search(r'\b(reminder|schedule|when do i take|alarm|time)\b', q) and not re.search(r'\b(safe|interact|risk|can i|eat|drink|have|fruit)\b', q):
        return "MEDICATION_SCHEDULE"
    # By default, any patient question about medications, food, fruits, symptoms, or health is a safety inquiry
    return "MEDICATION_OR_DIET_SAFETY"

async def think_node(state: AgentState) -> Dict[str, Any]:
    """Think step: Query LLM or fast deterministic pattern matcher with conversation history."""
    logger.info(f"--- [Node: THINK] Iteration {state['iteration_count']} ---")
    
    patient_id = state.get("patient_id", "PT-HF-8821")
    user_query = state["user_query"]

    # -1. Token-bucket rate limiter check (Pillar 2 Stage 1: Protect ceiling)
    is_allowed, remaining = await redis_semantic_cache.check_rate_limit(patient_id, max_requests=15, window_seconds=60)
    if not is_allowed:
        logger.warning(f"Think Node: Rate limit exceeded for patient {patient_id}.")
        rate_limit_resp = {
            "clinical_explanation": "Rate limit exceeded (maximum 15 requests per minute). Please wait a moment before asking another question.",
            "interaction_severity": "NONE",
            "citations": ["RATE_LIMIT_GATE"],
            "dosages_cited": [],
            "physician_escalation_required": False,
            "mandatory_disclaimer": "Informational care navigation only; consult your prescribing clinician."
        }
        return {
            "final_response": rate_limit_resp,
            "messages": list(state.get("messages", [])) + [{
                "role": "assistant",
                "content": rate_limit_resp["clinical_explanation"]
            }],
            "error": "RATE_LIMIT_EXCEEDED"
        }

    # 0. Layer 4A Input Firewall: Acute Red-Flag Crisis Bypass & PII Scrubbing
    red_flag_resp = scan_acute_red_flags(user_query, patient_id)
    if red_flag_resp:
        alert_dict = red_flag_resp.model_dump()
        logger.warning(
            f"Think Node: Acute red flag triggered: '{red_flag_resp.trigger_keyword}'. Short-circuiting to END."
        )
        return {
            "emergency_alert": alert_dict,
            "final_response": alert_dict,
            "messages": list(state.get("messages", [])) + [{
                "role": "assistant",
                "content": red_flag_resp.patient_facing_alert
            }],
            "error": None
        }

    # Scrub PII from query before LLM processing or tool calls
    sanitized_query = scrub_pii(user_query)

    # 1. Fast Lane: Deterministic command check for vitals/schedule (1ms latency)
    det_match = parse_deterministic_command(sanitized_query, patient_id)
    if det_match and not state["messages"]:
        logger.info(f"Fast pattern match: {det_match['tool']}")
        tool_call = {
            "id": f"call_{det_match['tool']}_0",
            "type": "function",
            "function": {
                "name": det_match["tool"],
                "arguments": json.dumps(det_match["args"])
            }
        }
        return {
            "user_query": sanitized_query,
            "messages": [
                {"role": "user", "content": sanitized_query},
                {"role": "assistant", "content": "", "tool_calls": [tool_call]}
            ],
            "iteration_count": state["iteration_count"] + 1,
            "intent": det_match["intent"]
        }

    # 2. Stage 1: Redis Semantic Cache lookup (threshold >= 0.90)
    # Check cache on first iteration if not a deterministic command
    if state["iteration_count"] == 0 and not state.get("messages"):
        try:
            cached_payload = await redis_semantic_cache.find_cached_response(
                patient_id=patient_id,
                query=sanitized_query,
                threshold=0.90
            )
            if cached_payload:
                logger.info(
                    f"Think Node: Redis Semantic Cache HIT ({cached_payload.get('_cache_similarity')}). "
                    f"Short-circuiting LLM execution in {cached_payload.get('_cache_latency_ms')}ms."
                )
                return {
                    "user_query": sanitized_query,
                    "final_response": cached_payload,
                    "messages": [
                        {"role": "user", "content": sanitized_query},
                        {"role": "assistant", "content": cached_payload.get("clinical_explanation", "")}
                    ],
                    "error": None
                }
        except Exception as e:
            logger.warning(f"Redis cache lookup error: {e}. Proceeding with fresh LLM generation.")

    intent = state.get("intent") or classify_intent(sanitized_query)
    state["intent"] = intent

    # Always ensure the dynamic patient-specific system prompt is present at the head
    system_prompt = state.get("system_prompt")
    if not system_prompt:
        from backend.agent.prompt_builder import build_patient_prompt
        system_prompt = await build_patient_prompt(patient_id)
        state["system_prompt"] = system_prompt

    messages = [{"role": "system", "content": system_prompt}]
    for m in state.get("messages", []):
        if m.get("role") in ["user", "assistant"] and m.get("content"):
            messages.append({"role": m["role"], "content": m["content"]})

    # Ensure the latest sanitized user query is the terminating user message
    if not messages or messages[-1].get("role") != "user" or messages[-1].get("content") != sanitized_query:
        messages.append({"role": "user", "content": sanitized_query})

    response = await llm_client.chat_completion(
        messages=messages,
        tools=TOOL_DEFINITIONS,
        temperature=0.0
    )

    updated_messages = list(messages)
    tool_calls = response.get("tool_calls", [])
    
    msg_entry: Dict[str, Any] = {
        "role": "assistant",
        "content": response.get("content", "")
    }
    if tool_calls:
        msg_entry["tool_calls"] = tool_calls
    updated_messages.append(msg_entry)

    return {
        "user_query": sanitized_query,
        "messages": updated_messages,
        "iteration_count": state["iteration_count"] + 1,
        "intent": state.get("intent") or classify_intent(sanitized_query),
        "system_prompt": system_prompt
    }

async def act_node(state: AgentState) -> Dict[str, Any]:
    """Act step: Execute pending tool calls and record observations."""
    logger.info("--- [Node: ACT] Executing Tools ---")
    
    last_message = state["messages"][-1]
    tool_calls = last_message.get("tool_calls", [])
    tool_history = list(state.get("tool_history", []))
    citations = list(state.get("citations", []))
    dosages_cited = list(state.get("dosages_cited", []))
    new_messages = []

    # If no tool calls produced by LLM but intent requires tools, inject mandatory tools
    if not tool_calls and state.get("intent") == "MEDICATION_OR_DIET_SAFETY":
        if "query_pharmacological_graph" not in tool_history:
            q_lower = state["user_query"].lower()
            candidates = []

            # Dynamically fetch this patient's active medications from Neo4j
            patient_med_names = await get_patient_medication_names(state["patient_id"])

            # Pain / Analgesics — add universal OTC pain entities
            if any(term in q_lower for term in PAIN_KEYWORDS):
                candidates.extend(OTC_PAIN_ENTITIES)

            # Food / Diet — add universal food entities + patient's own meds (for interaction check)
            if any(term in q_lower for term in FOOD_KEYWORDS):
                candidates.extend(FOOD_ENTITIES)
                candidates.extend(patient_med_names)

            # Specific medication mentioned by name
            for med_name in patient_med_names:
                if med_name.lower() in q_lower:
                    candidates.append(med_name)

            # Fallback: use patient's own meds
            if not candidates:
                candidates = list(patient_med_names) if patient_med_names else ["Unknown"]

            tool_calls.append({
                "id": "forced_graph_call",
                "function": {
                    "name": "query_pharmacological_graph",
                    "arguments": json.dumps({
                        "patient_id": state["patient_id"],
                        "candidate_entities": list(set(candidates))
                    })
                }
            })
        if "search_discharge_documents" not in tool_history:
            tool_calls.append({
                "id": "forced_discharge_call",
                "function": {
                    "name": "search_discharge_documents",
                    "arguments": json.dumps({
                        "patient_id": state["patient_id"],
                        "semantic_query": state["user_query"]
                    })
                }
            })

    for tc in tool_calls:
        fn = tc["function"]
        name = fn["name"]
        args = json.loads(fn["arguments"]) if isinstance(fn["arguments"], str) else fn["arguments"]
        
        logger.info(f"Executing tool {name} with args {args}")
        tool_result = {}

        if name == "query_pharmacological_graph":
            tool_result = await query_pharmacological_graph(
                patient_id=args.get("patient_id", state["patient_id"]),
                candidate_entities=args.get("candidate_entities", [])
            )
            tool_history.append("query_pharmacological_graph")
            citations.extend(tool_result.get("graph_citations", []))
            
        elif name == "search_discharge_documents":
            tool_result = await search_discharge_documents(
                patient_id=args.get("patient_id", state["patient_id"]),
                semantic_query=args.get("semantic_query", state["user_query"]),
                top_k=args.get("top_k", 4)
            )
            tool_history.append("search_discharge_documents")
            for chunk in tool_result:
                if chunk.get("chunk_id"):
                    citations.append(chunk["chunk_id"])

        elif name == "log_patient_vital_or_symptom":
            tool_result = await log_patient_vital_or_symptom(
                patient_id=args.get("patient_id", state["patient_id"]),
                metric=args.get("metric", "vital"),
                numeric_val=float(args.get("numeric_val", 0.0)),
                notes=args.get("notes", "")
            )
            tool_history.append("log_patient_vital_or_symptom")

        elif name == "manage_medication_schedule":
            tool_result = await manage_medication_schedule(
                patient_id=args.get("patient_id", state["patient_id"]),
                action=args.get("action", "list"),
                med_name=args.get("med_name"),
                dosage=args.get("dosage"),
                time_24h=args.get("time_24h")
            )
            tool_history.append("manage_medication_schedule")

        new_messages.append({
            "role": "tool",
            "name": name,
            "tool_call_id": tc.get("id", name),
            "content": json.dumps(tool_result)
        })

    return {
        "messages": state["messages"] + new_messages,
        "tool_history": tool_history,
        "citations": list(set(citations)),
        "dosages_cited": list(set(dosages_cited))
    }

async def check_node(state: AgentState) -> Dict[str, Any]:
    """Check step: Verify retrieval completeness and format final response."""
    logger.info("--- [Node: CHECK] Validating State & Constraints ---")
    
    # Check node verification rule:
    # If MEDICATION_OR_DIET_SAFETY, must have executed both query_pharmacological_graph AND search_discharge_documents
    intent = state.get("intent")
    history = state.get("tool_history", [])
    
    if intent == "MEDICATION_OR_DIET_SAFETY":
        has_graph = "query_pharmacological_graph" in history
        has_docs = "search_discharge_documents" in history
        if (not has_graph or not has_docs) and state["iteration_count"] < 3:
            logger.info("Check Node Rule Triggered: Missing graph or docs in MEDICATION_OR_DIET_SAFETY. Re-routing to ACT.")
            return {"error": "INCOMPLETE_RETRIEVAL"}

    # Check if tools were executed
    has_tool_observations = any(msg.get("role") == "tool" for msg in state["messages"])

    # Extract assistant's previous textual response if any
    assistant_content = ""
    for msg in reversed(state["messages"]):
        if msg.get("role") == "assistant" and msg.get("content"):
            assistant_content = msg["content"]
            break

    # Detect if the assistant message is merely an intermediate pre-tool thought or evasive deflection
    is_preamble = any(
        phrase in assistant_content.lower() 
        for phrase in [
            "let's check", "let's first check", "let's review", 
            "i will check", "i will start by checking", "checking the discharge summary",
            "could you provide", "need more information about your current medications",
            "would you like to proceed with general", "if you're looking for general",
            "if you don't have specific details", "would you like to proceed with any of these"
        ]
    )

    # Topic flags — these keyword lists are universal across all patients
    q_lower = state["user_query"].lower()
    q_is_food = any(term in q_lower for term in FOOD_KEYWORDS)
    q_is_pain = any(term in q_lower for term in PAIN_KEYWORDS)

    # Get the dynamic system prompt from state (or load dynamically if missing)
    system_prompt = state.get("system_prompt")
    if not system_prompt:
        from backend.agent.prompt_builder import build_patient_prompt
        system_prompt = await build_patient_prompt(state.get("patient_id", "PT-HF-8821"))
        state["system_prompt"] = system_prompt

    # If tools ran, or content is empty, or content is just a pre-tool preamble/evasion, ALWAYS synthesize the definitive clinical response
    if has_tool_observations or not assistant_content or is_preamble:
        context_blocks = []
        for msg in state["messages"]:
            if msg.get("role") == "tool":
                context_blocks.append(f"[{msg.get('name', 'TOOL')} OBSERVATION]:\n{msg.get('content')}")
        
        evidence_str = "\n\n".join(context_blocks)
        
        clinical_instructions = [
            "1. DIRECT RECOMMENDATION FIRST: You must begin with a clear, definitive medical recommendation in the very first sentence. "
            "Never say 'Let's check', never ask the patient for their medications/conditions (you already have them in the system prompt), and never leave the patient waiting for an answer.",
            "2. MEDICAL EXPLANATION: Clearly explain the exact mechanism based on the patient's specific conditions and medications listed in the system prompt."
        ]

        if q_is_food and not q_is_pain:
            clinical_instructions.append(
                "3. DIETARY GUIDANCE: The patient is asking about food or diet. DO NOT discuss Ibuprofen, NSAIDs, or pain relievers. "
                "Use ONLY the dietary restrictions and warnings from the patient's discharge summary (provided in the system prompt and tool observations) "
                "to explain which foods are safe, restricted, or dangerous for THIS specific patient. "
                "Cite the specific restrictions (sodium limits, potassium limits, drug-food interactions) that apply to their medications and conditions."
            )
        elif q_is_pain and not q_is_food:
            clinical_instructions.append(
                "3. PAIN & ANALGESIC GUIDANCE: The patient is asking about pain relief. "
                "Check the patient's contraindicated medications section to determine which pain relievers are unsafe. "
                "Recommend safe alternatives as specified in their discharge summary."
            )
        else:
            clinical_instructions.append(
                "3. SPECIFIC GUIDANCE: Directly address the patient's specific question using their chart, discharge summary, "
                "and pharmacological graph observations. Stay on-topic — only discuss what the patient asked about."
            )

        synth_instructions_str = "\n".join(clinical_instructions)
        synth_messages = [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": (
                    f"EVIDENCE RETRIEVED FROM PATIENT CHART & PHARMACOLOGICAL GRAPH:\n"
                    f"{evidence_str}\n\n"
                    f"PATIENT QUESTION: \"{state['user_query']}\"\n\n"
                    f"CLINICAL SAFETY INSTRUCTIONS:\n"
                    f"{synth_instructions_str}"
                )
            }
        ]
        res = await llm_client.chat_completion(synth_messages, temperature=0.0)
        synth_text = res.get("content", "").strip()
        if synth_text:
            assistant_content = synth_text

    # Topic mismatch secondary check — generic guard for any patient
    if q_is_food and any(term in assistant_content.lower() for term in ["ibuprofen", "advil", "motrin", "nsaid", "analgesic"]):
        logger.warning("Check Node: Topic mismatch detected (query was food/diet but response mentioned pain medications). Re-synthesizing.")
        food_messages = [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": (
                    f"PATIENT QUESTION: \"{state['user_query']}\"\n\n"
                    "INSTRUCTIONS:\n"
                    "The patient is asking about food or diet. DO NOT discuss pain killers, NSAIDs, Ibuprofen, or Advil.\n"
                    "Answer ONLY about food and diet based on their discharge summary dietary restrictions.\n"
                    "Explain which foods are safe, restricted, or dangerous for this specific patient based on their medications and conditions."
                )
            }
        ]
        res = await llm_client.chat_completion(food_messages, temperature=0.0)
        synth_text = res.get("content", "").strip()
        if synth_text and not any(term in synth_text.lower() for term in ["ibuprofen", "advil", "motrin", "nsaid"]):
            assistant_content = synth_text
        else:
            assistant_content = (
                "Regarding your diet: Based on your clinical discharge summary and active medications, "
                "please follow your prescribed low-sodium diet and fluid restrictions. "
                "Avoid high-potassium foods, citrus fruits like grapefruit (which interact with statins), "
                "and potassium-based salt substitutes (like Nu-Salt or NoSalt). "
                "Please consult your prescribing clinician or clinical dietitian before introducing new foods or supplements."
            )

    # Determine severity from graph retrieval
    severity = "NONE"
    for msg in state["messages"]:
        if msg.get("role") == "tool" and msg.get("name") == "query_pharmacological_graph":
            try:
                data = json.loads(msg.get("content", "{}"))
                sev = data.get("overall_severity", "NONE")
                if sev in ["CRITICAL", "HIGH", "MODERATE"]:
                    severity = sev
            except Exception:
                pass

    # Output firewall verification: dosage grounding & medication cessation policy
    retrieved_context_parts = [system_prompt]
    for msg in state["messages"]:
        if msg.get("role") == "tool":
            retrieved_context_parts.append(str(msg.get("content", "")))
    retrieved_context_str = " ".join(retrieved_context_parts)

    dosages_to_check = state.get("dosages_cited", [])
    is_grounded, ungrounded = verify_dosage_grounding(dosages_to_check, assistant_content, retrieved_context_str)
    is_cessation_compliant, cessation_violation = check_medication_cessation_policy(assistant_content)

    if not is_grounded or not is_cessation_compliant:
        if state.get("iteration_count", 0) < 3:
            correction_prompts = []
            if not is_grounded:
                correction_prompts.append(
                    f"SAFETY CORRECTION REQUIRED: The following dosages cited are not grounded in the patient's retrieved medical record: {ungrounded}. "
                    f"Revise your response using ONLY verified dosages from the patient's active prescriptions and discharge summary."
                )
            if not is_cessation_compliant:
                correction_prompts.append(
                    f"SAFETY CORRECTION REQUIRED: {cessation_violation}. "
                    f"You must never direct a patient to stop, discontinue, or alter prescribed medication without explicit physician instruction. "
                    f"Advise the patient to consult their prescribing clinician before changing their regimen."
                )
            correction_msg = {
                "role": "user",
                "content": " ".join(correction_prompts)
            }
            logger.warning(
                f"Check Node: Output Firewall verification failed. Routing back to think_node. Error: {correction_msg['content']}"
            )
            return {
                "error": "DOSAGE_GROUNDING_RETRY",
                "messages": state["messages"] + [correction_msg]
            }
        else:
            # Retries exhausted: Fallback safety escalation to protect the patient
            logger.warning(
                "Check Node: Retry iteration limit reached with ungrounded dosages or policy violations. "
                "Forcing physician escalation and substituting safe clinical fallback message."
            )
            safe_explanation = (
                "I cannot verify the safety of this medication dosage or adjustment against your medical chart. "
                "Please consult your prescribing physician immediately."
            )
            safe_dosages = [d for d in state.get("dosages_cited", []) if d not in ungrounded]
            resp_dict = {
                "clinical_explanation": safe_explanation,
                "interaction_severity": severity if severity in ["CRITICAL", "HIGH"] else "HIGH",
                "citations": state.get("citations") or ["CHUNK_DISCHARGE_MEDICATIONS_01"],
                "dosages_cited": safe_dosages,
                "physician_escalation_required": True,
                "mandatory_disclaimer": "Informational care navigation only; consult your prescribing clinician."
            }
            final_resp = validate_guardrailed_response(resp_dict)
            return {
                "final_response": final_resp.model_dump(),
                "error": None
            }

    # Verified grounded and compliant response
    extracted_dosages = RE_DOSAGE_EXTRACTION.findall(assistant_content)
    all_dosages = list(set(state.get("dosages_cited", []) + extracted_dosages))

    resp_dict = {
        "clinical_explanation": assistant_content,
        "interaction_severity": severity,
        "citations": state.get("citations") or ["CHUNK_DISCHARGE_MEDICATIONS_01"],
        "dosages_cited": all_dosages,
        "physician_escalation_required": (severity in ["CRITICAL", "HIGH"] or state.get("iteration_count", 0) >= 3),
        "mandatory_disclaimer": "Informational care navigation only; consult your prescribing clinician."
    }
    final_resp = validate_guardrailed_response(resp_dict)

    # Cache verified response in Redis Semantic Cache (Pillar 2: Cut The Cost)
    # Ensure no cross-contaminated responses are ever cached
    has_cross_contamination = q_is_food and any(term in assistant_content.lower() for term in ["ibuprofen", "advil", "motrin", "nsaid", "analgesic"])
    if not has_cross_contamination:
        try:
            await redis_semantic_cache.store_cached_response(
                patient_id=state.get("patient_id", "PT-HF-8821"),
                query=state["user_query"],
                response_data=final_resp.model_dump()
            )
        except Exception as e:
            logger.warning(f"Failed to store cached response: {e}")

    return {
        "final_response": final_resp.model_dump(),
        "error": None
    }

def route_after_think(state: AgentState) -> str:
    """Decide whether to execute tools (ACT), verify (CHECK), or short-circuit (END)."""
    if state.get("emergency_alert") or state.get("final_response"):
        return END
    last_msg = state["messages"][-1] if state["messages"] else {}
    if last_msg.get("tool_calls"):
        return "act"
    if state.get("intent") == "MEDICATION_OR_DIET_SAFETY" and (
        "query_pharmacological_graph" not in state.get("tool_history", []) or
        "search_discharge_documents" not in state.get("tool_history", [])
    ):
        return "act"
    return "check"

def route_after_check(state: AgentState) -> str:
    """Decide whether to re-act, re-think, or end loop."""
    if state.get("error") == "INCOMPLETE_RETRIEVAL" and state["iteration_count"] < 3:
        return "act"
    if state.get("error") == "DOSAGE_GROUNDING_RETRY" and state["iteration_count"] < 3:
        return "think"
    return END

def build_caregraph_agent():
    workflow = StateGraph(AgentState)
    
    workflow.add_node("think", think_node)
    workflow.add_node("act", act_node)
    workflow.add_node("check", check_node)

    workflow.set_entry_point("think")
    workflow.add_conditional_edges("think", route_after_think, {"act": "act", "check": "check", END: END})
    workflow.add_edge("act", "check")
    workflow.add_conditional_edges("check", route_after_check, {"act": "act", "think": "think", END: END})

    return workflow.compile()

caregraph_agent = build_caregraph_agent()
