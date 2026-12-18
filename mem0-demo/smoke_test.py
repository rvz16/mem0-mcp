"""Проверка демо: сохранить факт и найти его через MCP-инструменты."""

import asyncio

from fastmcp import Client

URL = "http://localhost:8081/mcp"


async def main() -> None:
    async with Client(URL) as client:
        tools = await client.list_tools()
        print("tools:", [t.name for t in tools])

        added = await client.call_tool(
            "add_memory", {"text": "Пользователь предпочитает Python и FastAPI"}
        )
        print("add_memory:", added.content[0].text)

        found = await client.call_tool(
            "search_memories", {"query": "Какой backend-стек предпочитает пользователь?"}
        )
        print("search_memories:", found.content[0].text)


if __name__ == "__main__":
    asyncio.run(main())
