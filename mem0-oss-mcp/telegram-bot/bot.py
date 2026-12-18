"""One-agent Telegram demo. The agent uses Mem0 through MCP tools."""

import asyncio
import json
import logging
import os
from collections import defaultdict, deque

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
from openai import AsyncOpenAI
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters


logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger(__name__)
# HTTP request URLs include the Telegram bot token; keep httpx request logs quiet.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

MCP_URL = os.getenv("MCP_URL", "http://localhost:8081/mcp")
OPENROUTER_MODEL = os.getenv(
    "OPENROUTER_MODEL", "nvidia/nemotron-3-super-120b-a12b:free"
)
BOT_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
ALLOWED_USER_IDS = {
    int(value.strip())
    for value in os.getenv("TELEGRAM_ALLOWED_USER_IDS", "").split(",")
    if value.strip()
}
client = AsyncOpenAI(
    api_key=os.environ["OPENROUTER_API_KEY"],
    base_url=os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
)

SYSTEM_PROMPT = (
    "Ты русскоязычный помощник. Отвечай понятно и кратко. "
    "Для персонализации ищи сведения инструментом search_memories. "
    "Если пользователь сообщает устойчивый факт о себе или предпочтение, "
    "сохрани его инструментом add_memory. Не утверждай, что факт сохранён, "
    "пока инструмент не завершился успешно."
)
histories: dict[int, deque] = defaultdict(lambda: deque(maxlen=12))
chat_locks: dict[int, asyncio.Lock] = defaultdict(asyncio.Lock)


def as_openai_tools(mcp_tools):
    return [
        {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description or tool.name,
                "parameters": tool.inputSchema,
            },
        }
        for tool in mcp_tools
    ]


async def run_agent(chat_id: int, user_text: str) -> str:
    async with chat_locks[chat_id]:
        async with streamablehttp_client(MCP_URL) as (read_stream, write_stream, _):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                mcp_tools = (await session.list_tools()).tools
                tools = as_openai_tools(mcp_tools)
                tool_names = {tool.name for tool in mcp_tools}

                messages = [{"role": "system", "content": SYSTEM_PROMPT}]
                messages.extend(histories[chat_id])
                messages.append({"role": "user", "content": user_text})

                for _ in range(5):
                    response = None
                    for attempt in range(2):
                        raw_response = await client.chat.completions.with_raw_response.create(
                            model=OPENROUTER_MODEL,
                            messages=messages,
                            tools=tools,
                            tool_choice="auto",
                            temperature=0.2,
                        )
                        try:
                            response = json.loads(raw_response.http_response.text)
                        except json.JSONDecodeError:
                            response = {}
                        choices = response.get("choices")
                        if isinstance(choices, list) and choices:
                            break
                        logger.warning(
                            "OpenRouter returned no choices (model=%s, provider=%s, attempt=%s)",
                            response.get("model"),
                            response.get("provider"),
                            attempt + 1,
                        )
                        if attempt == 0:
                            await asyncio.sleep(0.5)
                    choices = response.get("choices") if response else None
                    if not isinstance(choices, list) or not choices:
                        return "Модель сейчас не вернула ответ. Попробуйте ещё раз чуть позже."
                    assistant_message = choices[0].get("message") or {}
                    tool_calls = assistant_message.get("tool_calls") or []
                    if not tool_calls:
                        answer = assistant_message.get("content") or "Не получилось сформировать ответ."
                        histories[chat_id].extend(
                            [
                                {"role": "user", "content": user_text},
                                {"role": "assistant", "content": answer},
                            ]
                        )
                        return answer

                    messages.append(
                        {
                            key: assistant_message[key]
                            for key in ("role", "content", "tool_calls", "refusal")
                            if key in assistant_message
                        }
                    )
                    for call in tool_calls:
                        name = call.get("function", {}).get("name", "")
                        if name not in tool_names:
                            output = f"Неизвестный MCP-инструмент: {name}"
                        else:
                            try:
                                raw_arguments = call.get("function", {}).get("arguments") or "{}"
                                arguments = (
                                    raw_arguments
                                    if isinstance(raw_arguments, dict)
                                    else json.loads(raw_arguments)
                                )
                                result = await session.call_tool(name, arguments)
                                output = "\n".join(
                                    block.text for block in result.content if hasattr(block, "text")
                                )
                                if result.isError:
                                    output = f"Ошибка MCP: {output}"
                            except Exception as exc:  # return tool error to the model
                                logger.exception("MCP tool call failed: %s", name)
                                output = f"Ошибка вызова инструмента {name}: {exc}"
                        messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": call.get("id", ""),
                                "content": output,
                            }
                        )

                return "Я не смог завершить запрос за несколько шагов. Попробуйте переформулировать."


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message:
        if not is_allowed(update):
            await update.message.reply_text("У вас нет доступа к этому демо-боту.")
            return
        await update.message.reply_text(
            "Привет! Я демо-агент с долговременной памятью. "
            "Расскажите о своих предпочтениях или задайте вопрос. Команда /reset очищает контекст диалога."
        )


async def reset(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_allowed(update):
        if update.message:
            await update.message.reply_text("У вас нет доступа к этому демо-боту.")
        return
    if update.effective_chat:
        histories.pop(update.effective_chat.id, None)
    if update.message:
        await update.message.reply_text("Контекст диалога очищен. Сохранённая долговременная память осталась.")


async def on_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.message or not update.message.text or not update.effective_chat:
        return
    if not is_allowed(update):
        await update.message.reply_text("У вас нет доступа к этому демо-боту.")
        return
    try:
        answer = await run_agent(update.effective_chat.id, update.message.text)
    except Exception:
        logger.exception("Agent request failed")
        answer = "Не удалось обработать запрос. Проверьте доступность агента и MCP-сервера."
    await update.message.reply_text(answer)


def is_allowed(update: Update) -> bool:
    return bool(
        update.effective_user
        and ALLOWED_USER_IDS
        and update.effective_user.id in ALLOWED_USER_IDS
    )


def main() -> None:
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("reset", reset))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_message))
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
