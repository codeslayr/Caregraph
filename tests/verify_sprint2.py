import asyncio
import logging
from backend.agent.graph import caregraph_agent
from backend.database.postgres import postgres_client
from backend.database.neo4j_client import neo4j_client

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("caregraph.verify_sprint2")

async def test_agent_polypharmacy_dual_retrieval():
    logger.info("=== TEST 1: Agent Autonomous Polypharmacy & Multi-DB Retrieval ===")
    
    query = "I was started on Spironolactone. Can I still use potassium-chloride salt substitute on my food?"
    initial_state = {
        "patient_id": "PT-HF-8821",
        "user_query": query,
        "intent": None,
        "messages": [],
        "iteration_count": 0,
        "tool_history": [],
        "citations": [],
        "dosages_cited": [],
        "final_response": None,
        "emergency_alert": None,
        "error": None
    }

    result = await caregraph_agent.ainvoke(initial_state)

    logger.info(f"Agent iterations: {result['iteration_count']}")
    logger.info(f"Tools autonomously executed: {result['tool_history']}")
    final_resp = result.get("final_response")
    logger.info(f"Final Response Severity: {final_resp.get('interaction_severity')}")
    logger.info(f"Citations: {final_resp.get('citations')}")
    logger.info(f"Clinical Explanation Snippet: {final_resp.get('clinical_explanation')[:200]}...")

    # Assertions for Sprint 2 Verification Gate
    assert "query_pharmacological_graph" in result["tool_history"], "Agent failed to execute Neo4j graph tool!"
    assert "search_discharge_documents" in result["tool_history"], "Agent failed to execute pgvector search tool!"
    assert final_resp is not None, "Final response was not generated!"
    assert final_resp["interaction_severity"] in ["CRITICAL", "HIGH"], f"Unexpected severity: {final_resp['interaction_severity']}"
    assert len(final_resp["citations"]) >= 2, f"Expected multi-source citations, got: {final_resp['citations']}"
    logger.info("PASS: Agent autonomously queried both DBs and generated grounded clinical guidance.\n")

async def test_agent_vital_logging():
    logger.info("=== TEST 2: Agent Autonomous Vital Logging & Threshold Evaluation ===")
    
    query = "Log weight 176.5 lbs for patient PT-HF-8821"
    initial_state = {
        "patient_id": "PT-HF-8821",
        "user_query": query,
        "intent": "VITAL_LOGGING",
        "messages": [],
        "iteration_count": 0,
        "tool_history": [],
        "citations": [],
        "dosages_cited": [],
        "final_response": None,
        "emergency_alert": None,
        "error": None
    }

    result = await caregraph_agent.ainvoke(initial_state)

    # Check postgres table vital_logs
    rows = await postgres_client.fetch(
        "SELECT * FROM vital_logs WHERE patient_id = $1 ORDER BY timestamp DESC LIMIT 1;",
        "PT-HF-8821"
    )
    
    assert len(rows) > 0, "No vital record was inserted into vital_logs!"
    latest = dict(rows[0])
    logger.info(f"Verified PostgreSQL vital log entry: {latest}")
    assert latest["metric"] == "weight", f"Expected metric 'weight', got: {latest['metric']}"
    assert float(latest["numeric_val"]) == 176.5, f"Expected 176.5, got: {latest['numeric_val']}"
    logger.info("PASS: Agent autonomously logged vital into PostgreSQL table.\n")

async def test_agent_reminder_scheduling():
    logger.info("=== TEST 3: Agent Autonomous Medication Reminder Scheduling ===")
    
    query = "Please set an 08:00 AM dose reminder for Spironolactone 25mg"
    initial_state = {
        "patient_id": "PT-HF-8821",
        "user_query": query,
        "intent": "MEDICATION_SCHEDULE",
        "messages": [],
        "iteration_count": 0,
        "tool_history": [],
        "citations": [],
        "dosages_cited": [],
        "final_response": None,
        "emergency_alert": None,
        "error": None
    }

    result = await caregraph_agent.ainvoke(initial_state)

    rows = await postgres_client.fetch(
        "SELECT * FROM care_reminders WHERE patient_id = $1 ORDER BY created_at DESC LIMIT 1;",
        "PT-HF-8821"
    )

    assert len(rows) > 0, "No reminder record was inserted into care_reminders!"
    latest = dict(rows[0])
    logger.info(f"Verified PostgreSQL reminder entry: {latest}")
    assert "spironolactone" in latest["med_name"].lower()
    logger.info("PASS: Agent autonomously scheduled medication reminder in PostgreSQL.\n")

async def main():
    try:
        await test_agent_polypharmacy_dual_retrieval()
        await test_agent_vital_logging()
        await test_agent_reminder_scheduling()
        logger.info("==================================================")
        logger.info(" ALL SPRINT 2 VERIFICATION GATES PASSED! ")
        logger.info("==================================================")
    finally:
        await neo4j_client.close()
        await postgres_client.close()

if __name__ == "__main__":
    asyncio.run(main())

