"""Минимальный Mem0 MCP-сервер для демо в AI Studio.

Два инструмента: add_memory и search_memories.
Память Mem0 Platform, фиксированный user_id.
"""

import json
import os

from fastmcp import FastMCP
from mem0 import MemoryClient

USER_ID = "ai-studio-demo-user"

api_key = os.environ.get("MEM0_API_KEY")
if not api_key:
    raise SystemExit("MEM0_API_KEY is not set (см. .env)")

client = MemoryClient(api_key=api_key)
mcp = FastMCP("mem0-demo")


@mcp.tool
def add_memory(text: str) -> str:
    """Сохранить факт о пользователе в долговременную память Mem0."""
    result = client.add(
        messages=[{"role": "user", "content": text}],
        user_id=USER_ID,
        version="v2",
    )
    return json.dumps({"stored": text, "result": result}, ensure_ascii=False)


@mcp.tool
def search_memories(query: str) -> str:
    """Найти релевантные факты о пользователе в памяти Mem0."""
    results = client.search(
        query=query,
        version="v2",
        filters={"user_id": USER_ID},
    )
    memories = [
        {"memory": item.get("memory"), "score": item.get("score")}
        for item in (results if isinstance(results, list) else results.get("results", []))
    ]
    return json.dumps({"query": query, "memories": memories}, ensure_ascii=False)


if __name__ == "__main__":
    mcp.run(transport="http", host="0.0.0.0", port=8081, path="/mcp")
