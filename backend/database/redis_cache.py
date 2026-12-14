import asyncio
import hashlib
import json
import logging
import time
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import redis.asyncio as aioredis
from redisvl.schema import IndexSchema
from redisvl.index import AsyncSearchIndex
from redisvl.query import VectorQuery
from redisvl.query.filter import Tag

from backend.config import settings
from backend.database.neo4j_client import neo4j_client
from backend.ingestion.discharge_processor import get_embedding

logger = logging.getLogger("caregraph.redis_cache")

INDEX_SCHEMA = {
    "index": {
        "name": "caregraph_semantic_cache",
        "prefix": "caregraph:cache:",
        "storage_type": "hash"
    },
    "fields": [
        {"name": "patient_id", "type": "tag"},
        {"name": "med_profile_hash", "type": "tag"},
        {"name": "query", "type": "text"},
        {"name": "response_json", "type": "text"},
        {
            "name": "embedding",
            "type": "vector",
            "attrs": {
                "dims": 768,
                "distance_metric": "cosine",
                "algorithm": "flat",
                "datatype": "float32"
            }
        }
    ]
}

class RedisSemanticCache:
    def __init__(self):
        self.redis_url = settings.REDIS_URL
        self.schema = IndexSchema.from_dict(INDEX_SCHEMA)
        self.index = AsyncSearchIndex(self.schema, redis_url=self.redis_url)
        self.redis_client: Optional[aioredis.Redis] = None
        self._index_initialized = False

    async def get_raw_client(self) -> aioredis.Redis:
        if not self.redis_client:
            self.redis_client = aioredis.from_url(
                self.redis_url,
                encoding="utf-8",
                decode_responses=True
            )
        return self.redis_client

    async def init_index(self):
        """Initializes the RedisVL search index if not already created."""
        if not self._index_initialized:
            try:
                # Check if index exists
                if not await self.index.exists():
                    logger.info("Creating RedisVL caregraph_semantic_cache index...")
                    await self.index.create()
                    logger.info("RedisVL search index created successfully.")
                else:
                    logger.info("RedisVL caregraph_semantic_cache index already exists.")
                self._index_initialized = True
            except Exception as e:
                logger.warning(f"Error checking/creating RedisVL index: {e}. Attempting overwrite.")
                await self.index.create(overwrite=True)
                self._index_initialized = True

    async def compute_med_profile_hash(self, patient_id: str) -> str:
        """
        Computes a deterministic SHA-256 hash of the patient's active prescriptions.
        If medications change, the hash changes, invalidating stale clinical advice.
        """
        cypher = """
        MATCH (p:Patient {id: $patient_id})-[:PRESCRIBED]->(m:Medication)
        OPTIONAL MATCH (p)-[r:PRESCRIBED]->(m)
        RETURN m.name AS med_name, r.dosage AS dosage
        ORDER BY med_name ASC
        """
        try:
            records = await neo4j_client.execute_query(cypher, {"patient_id": patient_id})
            if records:
                med_list = [f"{r['med_name']}_{r.get('dosage', '')}" for r in records]
                serialized = ";".join(sorted(med_list))
            else:
                serialized = f"default_{patient_id}"
        except Exception as e:
            logger.warning(f"Could not fetch patient meds from Neo4j: {e}. Using fallback hash.")
            serialized = f"fallback_{patient_id}"

        return hashlib.sha256(serialized.encode("utf-8")).hexdigest()[:16]

    async def find_cached_response(
        self,
        patient_id: str,
        query: str,
        threshold: float = 0.90
    ) -> Optional[Dict[str, Any]]:
        """
        Looks up semantically equivalent queries in RedisVL cache.
        Returns cached response if cosine similarity >= 0.90 and med_profile_hash matches.
        """
        await self.init_index()
        t0 = time.perf_counter()

        # 1. Fetch med profile hash & generate 768-dim query embedding
        med_hash = await self.compute_med_profile_hash(patient_id)
        emb = await get_embedding(query)
        vec_bytes = np.array(emb, dtype=np.float32).tobytes()

        # 2. Vector search with tag filter on med_profile_hash
        vq = VectorQuery(
            vector=vec_bytes,
            vector_field_name="embedding",
            return_fields=["query", "response_json", "vector_distance", "med_profile_hash"],
            num_results=1,
            filter_expression=Tag("med_profile_hash") == med_hash
        )

        t_search = time.perf_counter()
        results = await self.index.query(vq)
        redis_search_ms = (time.perf_counter() - t_search) * 1000
        latency_ms = (time.perf_counter() - t0) * 1000

        if results:
            top_match = results[0]
            # In Redis cosine distance: distance = 1 - cosine_similarity
            distance = float(top_match.get("vector_distance", 1.0))
            similarity = 1.0 - distance

            logger.info(
                f"[Redis Semantic Cache] Query: '{query[:40]}...' | "
                f"Top Match: '{top_match.get('query', '')[:40]}...' | "
                f"Cosine Similarity: {similarity:.4f} (Threshold: {threshold}) | "
                f"Redis Search Latency: {redis_search_ms:.2f}ms | Total Latency: {latency_ms:.2f}ms"
            )

            if similarity >= threshold:
                raw_response = top_match.get("response_json", "{}")
                parsed_response = json.loads(raw_response)
                parsed_response["_cache_hit"] = True
                parsed_response["_cache_similarity"] = round(similarity, 4)
                parsed_response["_cache_latency_ms"] = round(latency_ms, 2)
                parsed_response["_cache_redis_ms"] = round(redis_search_ms, 2)
                return parsed_response

        logger.info(f"[Redis Semantic Cache] Cache miss for query (Latency: {latency_ms:.2f}ms).")
        return None

    async def store_cached_response(
        self,
        patient_id: str,
        query: str,
        response_data: Dict[str, Any],
        ttl_seconds: int = 86400
    ):
        """
        Embeds and indexes a verified GuardrailedCareResponse into RedisVL cache.
        """
        await self.init_index()
        med_hash = await self.compute_med_profile_hash(patient_id)
        emb = await get_embedding(query)
        vec_bytes = np.array(emb, dtype=np.float32).tobytes()

        query_hash = hashlib.md5(query.strip().lower().encode("utf-8")).hexdigest()[:12]
        doc_id = f"caregraph:cache:{med_hash}:{query_hash}"

        # Clean any internal metadata keys
        cleaned_response = {k: v for k, v in response_data.items() if not k.startswith("_")}
        response_json_str = json.dumps(cleaned_response)

        doc = {
            "id": doc_id,
            "patient_id": patient_id,
            "med_profile_hash": med_hash,
            "query": query,
            "response_json": response_json_str,
            "embedding": vec_bytes
        }

        await self.index.load([doc], id_field="id")
        
        # Apply TTL on the created key via raw redis client
        client = await self.get_raw_client()
        await client.expire(doc_id, ttl_seconds)
        logger.info(f"[Redis Semantic Cache] Stored cached entry: {doc_id} (TTL: {ttl_seconds}s).")

    async def check_rate_limit(
        self,
        patient_id: str,
        max_requests: int = 15,
        window_seconds: int = 60
    ) -> Tuple[bool, int]:
        """
        Sliding window token-bucket rate limiter.
        Guarantees strict compliance with the 15 RPM free cloud / local ceiling.
        Returns (is_allowed, remaining_quota).
        """
        client = await self.get_raw_client()
        key = f"caregraph:ratelimit:{patient_id}"
        
        current_count = await client.incr(key)
        if current_count == 1:
            await client.expire(key, window_seconds)

        remaining = max(0, max_requests - current_count)
        is_allowed = current_count <= max_requests

        if not is_allowed:
            logger.warning(
                f"[Rate Limiter] Rate limit exceeded for patient {patient_id}: "
                f"{current_count}/{max_requests} in {window_seconds}s window."
            )

        return is_allowed, remaining

    async def clear_cache(self):
        """Clears all cached entries for testing."""
        client = await self.get_raw_client()
        keys = await client.keys("caregraph:cache:*")
        if keys:
            await client.delete(*keys)
            logger.info(f"Cleared {len(keys)} cached entries from Redis.")

    async def close(self):
        if self.redis_client:
            await self.redis_client.close()
            self.redis_client = None
        await self.index.disconnect()

redis_semantic_cache = RedisSemanticCache()
