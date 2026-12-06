"""Central RAG settings loaded from the project .env file and environment."""

import os

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Deliberately let the project .env override inherited shell values, matching
# the service's documented credential behavior.
load_dotenv(override=True)


class RagSettings(BaseSettings):
    """Runtime configuration for ingestion, retrieval, and RAG observability."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    CSV_DIR: str = "data/CSV"
    KNOWLEDGE_BASE_JSON: str = "data/startup_knowledge_base.json"
    QDRANT_PATH: str = "data/qdrant"
    QDRANT_URL: str | None = None
    COLLECTION_NAME: str = "failed_startups_v2"

    DENSE_MODEL_NAME: str = "BAAI/bge-base-en-v1.5"
    SPARSE_MODEL_NAME: str = "Qdrant/bm25"
    RERANKER_MODEL_NAME: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    GENERATOR_MODEL_NAME: str = "qwen/qwen3.8-27b"
    ROUTER_MODEL_NAME: str = "openai/gpt-oss-120b"
    GROQ_API_KEY: str = ""
    GROQ_API_KEYS: str = ""
    GROQ_API_KEYS_LIST: list[str] = Field(default_factory=list, exclude=True)

    PREFETCH_LIMIT: int = 40
    RRF_TOP_K: int = 20
    FINAL_TOP_K: int = 5
    HIGH_CONFIDENCE_THRESHOLD: float = 0.65
    MEDIUM_CONFIDENCE_THRESHOLD: float = 0.40

    ENABLE_PHOENIX_TRACING: bool = True
    PHOENIX_ENDPOINT: str = "http://localhost:6006/v1/traces"
    REDIS_URL: str = "redis://localhost:6379/0"


settings = RagSettings()
settings.GROQ_API_KEYS_LIST = [
    key.strip()
    for key in settings.GROQ_API_KEYS.split(",")
    if key.strip()
]
if settings.GROQ_API_KEY.strip() and settings.GROQ_API_KEY.strip() not in settings.GROQ_API_KEYS_LIST:
    settings.GROQ_API_KEYS_LIST.append(settings.GROQ_API_KEY.strip())
if not settings.GROQ_API_KEY.strip() and settings.GROQ_API_KEYS_LIST:
    settings.GROQ_API_KEY = settings.GROQ_API_KEYS_LIST[0]
    os.environ["GROQ_API_KEY"] = settings.GROQ_API_KEYS_LIST[0]

# Compatibility aliases for existing ingestion/retrieval modules while those
# call sites migrate to the settings object and the v2 collection.
CSV_DIR = settings.CSV_DIR
KNOWLEDGE_BASE_JSON = settings.KNOWLEDGE_BASE_JSON
QDRANT_PATH = settings.QDRANT_PATH
QDRANT_DIR = settings.QDRANT_PATH
QDRANT_URL = settings.QDRANT_URL
COLLECTION_NAME = settings.COLLECTION_NAME
DENSE_MODEL_NAME = settings.DENSE_MODEL_NAME
SPARSE_MODEL_NAME = settings.SPARSE_MODEL_NAME
RERANKER_MODEL_NAME = settings.RERANKER_MODEL_NAME
GENERATOR_MODEL_NAME = settings.GENERATOR_MODEL_NAME
ROUTER_MODEL_NAME = settings.ROUTER_MODEL_NAME
GROQ_API_KEY = settings.GROQ_API_KEY
GROQ_API_KEYS = settings.GROQ_API_KEYS
GROQ_API_KEYS_LIST = settings.GROQ_API_KEYS_LIST
PREFETCH_LIMIT = settings.PREFETCH_LIMIT
RRF_TOP_K = settings.RRF_TOP_K
FINAL_TOP_K = settings.FINAL_TOP_K
HIGH_CONFIDENCE_THRESHOLD = settings.HIGH_CONFIDENCE_THRESHOLD
MEDIUM_CONFIDENCE_THRESHOLD = settings.MEDIUM_CONFIDENCE_THRESHOLD
ENABLE_PHOENIX_TRACING = settings.ENABLE_PHOENIX_TRACING
PHOENIX_ENDPOINT = settings.PHOENIX_ENDPOINT
REDIS_URL = settings.REDIS_URL

# Legacy model name remains for src/rag/embeddings.py's previous importers.
EMBEDDING_MODEL_NAME = settings.DENSE_MODEL_NAME
