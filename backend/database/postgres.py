import logging
from typing import Any, List, Optional
import asyncpg
from pgvector.asyncpg import register_vector
from backend.config import settings

logger = logging.getLogger("caregraph.postgres")

INIT_SCHEMA_SQL = """
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS patients (
    patient_id VARCHAR PRIMARY KEY,
    name VARCHAR NOT NULL,
    age INT NOT NULL,
    gender VARCHAR NOT NULL,
    egfr FLOAT NOT NULL,
    baseline_potassium FLOAT NOT NULL,
    primary_condition VARCHAR NOT NULL,
    discharge_date DATE NOT NULL,
    summary TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS patient_discharge_chunks (
    chunk_id VARCHAR PRIMARY KEY,
    patient_id VARCHAR REFERENCES patients(patient_id) ON DELETE CASCADE,
    section_header VARCHAR NOT NULL,
    content TEXT NOT NULL,
    chunk_index INT NOT NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    embedding vector(768)
);

CREATE INDEX IF NOT EXISTS idx_discharge_chunks_embedding 
ON patient_discharge_chunks USING hnsw (embedding vector_cosine_ops);

CREATE TABLE IF NOT EXISTS vital_logs (
    id SERIAL PRIMARY KEY,
    patient_id VARCHAR REFERENCES patients(patient_id) ON DELETE CASCADE,
    timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    metric VARCHAR NOT NULL,
    numeric_val FLOAT NOT NULL,
    unit VARCHAR NOT NULL,
    notes TEXT,
    alert_flag BOOLEAN NOT NULL DEFAULT FALSE
);

CREATE TABLE IF NOT EXISTS care_reminders (
    id SERIAL PRIMARY KEY,
    patient_id VARCHAR REFERENCES patients(patient_id) ON DELETE CASCADE,
    med_name VARCHAR NOT NULL,
    dosage VARCHAR NOT NULL,
    time_24h VARCHAR NOT NULL,
    status VARCHAR NOT NULL DEFAULT 'PENDING',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
"""

class PostgresClient:
    def __init__(self):
        # asyncpg requires postgresql:// or postgres:// rather than postgresql+asyncpg://
        raw_dsn = settings.POSTGRES_DSN
        if raw_dsn.startswith("postgresql+asyncpg://"):
            self.dsn = raw_dsn.replace("postgresql+asyncpg://", "postgresql://", 1)
        else:
            self.dsn = raw_dsn
        self.pool: Optional[asyncpg.Pool] = None

    async def connect(self) -> asyncpg.Pool:
        if not self.pool:
            logger.info("Initializing Postgres async connection pool...")
            # First ensure vector extension exists before registering codec
            init_conn = await asyncpg.connect(self.dsn)
            try:
                await init_conn.execute("CREATE EXTENSION IF NOT EXISTS vector;")
            finally:
                await init_conn.close()

            self.pool = await asyncpg.create_pool(
                dsn=self.dsn,
                init=self._init_connection,
                min_size=2,
                max_size=10
            )
        return self.pool

    async def _init_connection(self, conn: asyncpg.Connection):
        await register_vector(conn)

    async def close(self):
        if self.pool:
            await self.pool.close()
            self.pool = None
            logger.info("Postgres connection pool closed.")

    async def init_schema(self):
        pool = await self.connect()
        async with pool.acquire() as conn:
            await conn.execute(INIT_SCHEMA_SQL)
            logger.info("CareGraph PostgreSQL schema initialized successfully.")

    async def execute(self, query: str, *args):
        pool = await self.connect()
        async with pool.acquire() as conn:
            return await conn.execute(query, *args)

    async def fetch(self, query: str, *args) -> List[asyncpg.Record]:
        pool = await self.connect()
        async with pool.acquire() as conn:
            return await conn.fetch(query, *args)

    async def fetchrow(self, query: str, *args) -> Optional[asyncpg.Record]:
        pool = await self.connect()
        async with pool.acquire() as conn:
            return await conn.fetchrow(query, *args)

postgres_client = PostgresClient()
