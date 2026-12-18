"""Mem0 OSS MCP server backed by OpenRouter and local FastEmbed embeddings."""

import json
import os

from fastmcp import FastMCP
from mem0 import Memory


USER_ID = os.getenv("MEM0_USER_ID", "mem0-demo-user")
OPENROUTER_API_KEY = os.environ.pop("OPENROUTER_API_KEY", None)
if not OPENROUTER_API_KEY:
    raise SystemExit("OPENROUTER_API_KEY is not set (см. .env)")

OPENROUTER_BASE_URL = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
OPENROUTER_MODEL = os.getenv(
    "OPENROUTER_MODEL", "nvidia/nemotron-3-super-120b-a12b:free"
)
EMBEDDING_MODEL = os.getenv(
    "MEM0_EMBEDDING_MODEL", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
)
EMBEDDING_DIMS = int(os.getenv("MEM0_EMBEDDING_DIMS", "384"))

memory = Memory.from_config(
    {
        "llm": {
            "provider": "openai",
            "config": {
                "model": OPENROUTER_MODEL,
                "openai_base_url": OPENROUTER_BASE_URL,
                "api_key": OPENROUTER_API_KEY,
                "temperature": 0.2,
            },
        },
        "embedder": {
            "provider": "fastembed",
            "config": {
                "model": EMBEDDING_MODEL,
                "embedding_dims": EMBEDDING_DIMS,
            },
        },
        "vector_store": {
            "provider": "pgvector",
            "config": {
                "user": os.getenv("POSTGRES_USER", "mem0"),
                "password": os.environ["POSTGRES_PASSWORD"],
                "host": os.getenv("POSTGRES_HOST", "db"),
                "port": int(os.getenv("POSTGRES_PORT", "5432")),
                "dbname": os.getenv("POSTGRES_DB", "mem0"),
                "collection_name": os.getenv("MEM0_COLLECTION_NAME", "mem0_openrouter_384"),
                "embedding_model_dims": EMBEDDING_DIMS,
            },
        },
    }
)

mcp = FastMCP("mem0-oss-openrouter")


@mcp.tool
def add_memory(text: str) -> str:
    """Сохранить устойчивый факт или предпочтение пользователя в долговременную память."""
    result = memory.add(text, user_id=USER_ID)
    return json.dumps(result, ensure_ascii=False, default=str)


@mcp.tool
def search_memories(query: str) -> str:
    """Найти релевантные факты о пользователе в долговременной памяти."""
    result = memory.search(query, filters={"user_id": USER_ID})
    return json.dumps(result, ensure_ascii=False, default=str)


if __name__ == "__main__":
    mcp.run(transport="http", host="0.0.0.0", port=8081, path="/mcp")
