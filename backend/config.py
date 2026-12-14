import os
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field

class Settings(BaseSettings):
    # Model Execution Mode: 100% Local Inference via Ollama
    USE_LOCAL_LLM_ONLY: bool = Field(default=True, description="Enforce 100% local Ollama inference without cloud APIs")
    
    # Google AI Studio (Disabled when USE_LOCAL_LLM_ONLY is True)
    GEMINI_API_KEY: str = Field(default="", description="Optional Google Gemini API key")

    # Local Ollama Inference (Native Windows or WSL 2)
    OLLAMA_BASE_URL: str = Field(default="http://localhost:11434/v1")
    OLLAMA_RAW_URL: str = Field(default="http://localhost:11434")
    OLLAMA_EMBED_MODEL: str = Field(default="nomic-embed-text")
    OLLAMA_ROUTER_MODEL: str = Field(default="qwen2.5:3b")
    OLLAMA_DEEP_MODEL: str = Field(default="qwen2.5:3b")

    # PostgreSQL + pgvector
    POSTGRES_USER: str = Field(default="careuser")
    POSTGRES_PASSWORD: str = Field(default="carepassword")
    POSTGRES_DB: str = Field(default="caregraph_db")
    POSTGRES_HOST: str = Field(default="localhost")
    POSTGRES_PORT: int = Field(default=5432)
    POSTGRES_DSN: str = Field(
        default="postgresql+asyncpg://careuser:carepassword@localhost:5432/caregraph_db"
    )

    # Neo4j Knowledge Graph
    NEO4J_URI: str = Field(default="bolt://localhost:7687")
    NEO4J_USER: str = Field(default="neo4j")
    NEO4J_PASSWORD: str = Field(default="caregraph_secret")

    # Redis Stack
    REDIS_URL: str = Field(default="redis://localhost:6379")

    # Arize Phoenix
    PHOENIX_COLLECTOR_ENDPOINT: str = Field(default="http://localhost:6006/v1/traces")

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

settings = Settings()

