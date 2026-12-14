import logging
from typing import Any, Dict, List, Optional
from neo4j import AsyncGraphDatabase, AsyncDriver
from backend.config import settings

logger = logging.getLogger("caregraph.neo4j")

INIT_CONSTRAINTS_CYPHER = [
    "CREATE CONSTRAINT IF NOT EXISTS FOR (p:Patient) REQUIRE p.id IS UNIQUE;",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (m:Medication) REQUIRE m.name IS UNIQUE;",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (a:ActiveIngredient) REQUIRE a.name IS UNIQUE;",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (c:Condition) REQUIRE c.name IS UNIQUE;",
    "CREATE CONSTRAINT IF NOT EXISTS FOR (f:FoodOrSupplement) REQUIRE f.name IS UNIQUE;"
]

class Neo4jClient:
    def __init__(self):
        self.uri = settings.NEO4J_URI
        self.auth = (settings.NEO4J_USER, settings.NEO4J_PASSWORD)
        self.driver: Optional[AsyncDriver] = None

    async def connect(self) -> AsyncDriver:
        if not self.driver:
            logger.info("Initializing Neo4j Async Driver...")
            self.driver = AsyncGraphDatabase.driver(
                self.uri,
                auth=self.auth
            )
        return self.driver

    # Alias for compatibility
    init_driver = connect

    async def close(self):
        if self.driver:
            await self.driver.close()
            self.driver = None
            logger.info("Neo4j driver closed.")

    async def init_constraints(self):
        driver = await self.connect()
        async with driver.session() as session:
            for statement in INIT_CONSTRAINTS_CYPHER:
                await session.run(statement)
            logger.info("Neo4j schema constraints initialized.")

    async def execute_query(self, cypher: str, parameters: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        driver = await self.connect()
        async with driver.session() as session:
            result = await session.run(cypher, parameters or {})
            records = await result.data()
            return records

    async def execute_write(self, cypher: str, parameters: Optional[Dict[str, Any]] = None):
        driver = await self.connect()
        async with driver.session() as session:
            await session.run(cypher, parameters or {})

neo4j_client = Neo4jClient()

