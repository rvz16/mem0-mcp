"""Small end-to-end MCP check: save one fact and search for it."""

import asyncio
import argparse
import json
import os

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client


async def main(list_only: bool = False, search_only: bool = False) -> None:
    url = os.getenv("MCP_URL", "http://127.0.0.1:8081/mcp")
    async with streamablehttp_client(url) as (read_stream, write_stream, _):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            listed = await session.list_tools()
            print("Инструменты:", ", ".join(tool.name for tool in listed.tools))
            if list_only:
                return

            if not search_only:
                fact = "Пользователь предпочитает Python и FastAPI"
                added = await session.call_tool("add_memory", {"text": fact})
                print("Сохранение:", *(item.text for item in added.content if hasattr(item, "text")))

            query = "Какой backend-стек предпочитает пользователь?"
            found = await session.call_tool("search_memories", {"query": query})
            output = "\n".join(item.text for item in found.content if hasattr(item, "text"))
            print("Поиск:", output)
            try:
                payload = json.loads(output)
            except json.JSONDecodeError as exc:
                raise SystemExit(f"Инструмент вернул не JSON: {exc}") from exc
            results = payload.get("results", []) if isinstance(payload, dict) else payload
            if found.isError or not results:
                raise SystemExit("Поиск не вернул результат")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--list-only",
        action="store_true",
        help="проверить MCP и список инструментов без запроса к OpenRouter",
    )
    parser.add_argument(
        "--search-only",
        action="store_true",
        help="найти ранее сохранённый тестовый факт, не записывая новый",
    )
    args = parser.parse_args()
    asyncio.run(main(list_only=args.list_only, search_only=args.search_only))
