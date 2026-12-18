"""Демонстрация Mem0 MCP: сохранение факта и поиск по нему. Читаемый вывод."""

import asyncio
import json

from fastmcp import Client

URL = "http://localhost:8081/mcp"
FACT = "Пользователь предпочитает Python и FastAPI"
QUERY = "Какой backend-стек предпочитает пользователь?"


async def main() -> None:
    async with Client(URL) as client:
        tools = await client.list_tools()
        print("MCP-сервер:", URL)
        print("Инструменты:", ", ".join(t.name for t in tools))

        print(f"\n[1] add_memory  ← {FACT}")
        added = json.loads((await client.call_tool("add_memory", {"text": FACT})).content[0].text)
        print("    принято Mem0, event:", added["result"].get("event_id"))

        print("\n    ждём обработку Mem0 (извлечение факта)...")
        await asyncio.sleep(5)

        print(f"\n[2] search_memories  ← {QUERY}")
        found = json.loads(
            (await client.call_tool("search_memories", {"query": QUERY})).content[0].text
        )
        if not found["memories"]:
            print("    ничего не найдено — попробуйте ещё раз через несколько секунд")
        for m in found["memories"]:
            print(f"    → {m['memory']}")
            print(f"      score: {m['score']}")


if __name__ == "__main__":
    asyncio.run(main())
