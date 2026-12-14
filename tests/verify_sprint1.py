import asyncio
import time
import logging
from backend.database.neo4j_client import neo4j_client
from backend.database.postgres import postgres_client
from backend.ingestion.discharge_processor import get_embedding

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("caregraph.verify_sprint1")

async def test_neo4j_2hop_hyperkalemia():
    logger.info("=== TEST 1: Neo4j 2-Hop Hyperkalemia Traversal Gate (<50ms) ===")
    
    # Multi-hop query:
    # Starting from patient Eleanor Vance's active prescriptions,
    # find any drug/substance that interacts with Spironolactone or Lisinopril
    # with severity 'CRITICAL' or 'HIGH' causing hyperkalemia when co-administered with Potassium Chloride.
    cypher = """
    MATCH (p:Patient {id: $patient_id})-[:PRESCRIBED]->(m:Medication)-[:CONTAINS]->(a1:ActiveIngredient)
    MATCH (target:FoodOrSupplement {name: $substance})-[:CONTAINS]->(a2:ActiveIngredient)
    MATCH (a1)-[r:INTERACTS_WITH]->(a2)
    RETURN 
        m.name AS prescribed_drug,
        a1.name AS active_ingredient,
        target.name AS queried_substance,
        r.severity AS severity,
        r.mechanism AS clinical_mechanism
    """
    
    params = {
        "patient_id": "PT-HF-8821",
        "substance": "Potassium Chloride Salt Substitute"
    }

    # Warm up driver connection & Cypher query planner cache
    for _ in range(2):
        await neo4j_client.execute_query(cypher, params)

    start_time = time.perf_counter()
    records = await neo4j_client.execute_query(cypher, params)
    elapsed_ms = (time.perf_counter() - start_time) * 1000

    logger.info(f"Query returned {len(records)} path(s) in {elapsed_ms:.2f} ms")
    for r in records:
        logger.info(f"  -> Path Found: [{r['prescribed_drug']}] + [{r['queried_substance']}]")
        logger.info(f"     Severity: {r['severity']}")
        logger.info(f"     Mechanism: {r['clinical_mechanism']}")

    assert len(records) >= 1, "Expected at least 1 multi-hop interaction path for hyperkalemia!"
    assert elapsed_ms < 50.0, f"Query took {elapsed_ms:.2f}ms which violates the < 50ms SLA!"
    logger.info(f"PASS: Neo4j 2-hop hyperkalemia query met SLA ({elapsed_ms:.2f} ms < 50.0 ms)\n")

async def test_pgvector_semantic_retrieval():
    logger.info("=== TEST 2: PostgreSQL pgvector Semantic Discharge Retrieval ===")
    
    query_text = "Is potassium salt substitute allowed for food seasoning?"
    logger.info(f"Embedding test query: '{query_text}'...")
    emb = await get_embedding(query_text)

    sql = """
    SELECT 
        chunk_id, 
        section_header, 
        content,
        1 - (embedding <=> $1) AS cosine_similarity
    FROM patient_discharge_chunks
    WHERE patient_id = $2
    ORDER BY embedding <=> $1 ASC
    LIMIT 2;
    """
    
    start_time = time.perf_counter()
    rows = await postgres_client.fetch(sql, emb, "PT-HF-8821")
    elapsed_ms = (time.perf_counter() - start_time) * 1000

    logger.info(f"Retrieved {len(rows)} matching chunk(s) in {elapsed_ms:.2f} ms")
    for row in rows:
        logger.info(f"  -> Chunk: {row['chunk_id']} ({row['section_header']})")
        logger.info(f"     Cosine Similarity: {row['cosine_similarity']:.4f}")
        logger.info(f"     Snippet: {row['content'][:140]}...")

    assert len(rows) > 0, "No chunks returned from pgvector!"
    assert rows[0]['section_header'] in ["DIETARY RESTRICTIONS & WARNINGS", "DISCHARGE MEDICATIONS"], \
        f"Top chunk header unexpected: {rows[0]['section_header']}"
    assert rows[0]['cosine_similarity'] > 0.60, f"Similarity too low: {rows[0]['cosine_similarity']}"
    logger.info("PASS: pgvector semantic retrieval successfully returned relevant clinical section.\n")

async def main():
    try:
        await test_neo4j_2hop_hyperkalemia()
        await test_pgvector_semantic_retrieval()
        logger.info("==================================================")
        logger.info(" ALL SPRINT 1 VERIFICATION GATES PASSED! ")
        logger.info("==================================================")
    finally:
        await neo4j_client.close()
        await postgres_client.close()

if __name__ == "__main__":
    asyncio.run(main())
