# Mem0 MCP — демо для AI Studio

Минимальный MCP-сервер поверх Mem0 Platform. Два инструмента: `add_memory`, `search_memories`.
Фиксированный `user_id`: `ai-studio-demo-user`. Транспорт: Streamable HTTP, порт `8081`, путь `/mcp`.

## Файлы

- `server.py` — MCP-сервер (FastMCP + mem0ai)
- `Dockerfile`, `compose.yaml` — сборка и запуск
- `.env` — только `MEM0_API_KEY` (в git не хранится)

## Ключ

Ключ создаётся вручную на VM и в чат не отправляется:

```bash
cd ~/mem0-demo
nano .env        # MEM0_API_KEY=<ключ с https://app.mem0.ai>
chmod 600 .env
```

## Запуск

```bash
cd ~/mem0-demo
docker compose up -d --build
docker compose logs -f mem0-mcp
```

Остановка / перезапуск:

```bash
docker compose down
docker compose restart
```

## Демонстрация

Чтобы сохранить и найти факт с локальной машины, подставьте вместо `user@vm-host`
имя пользователя и адрес VM или SSH-алиас.

```bash
ssh user@vm-host 'cd ~/mem0-demo && docker compose exec -T mem0-mcp python - < demo.py'
```

Или уже находясь на VM:

```bash
cd ~/mem0-demo
docker compose exec -T mem0-mcp python - < demo.py
```

Ожидаемый вывод:

```
MCP-сервер: http://localhost:8081/mcp
Инструменты: add_memory, search_memories

[1] add_memory  ← Пользователь предпочитает Python и FastAPI
    принято Mem0, event: 99b623ac-...

[2] search_memories  ← Какой backend-стек предпочитает пользователь?
    → User prefers programming in Python and building web APIs with the FastAPI
      framework as his primary development stack for backend services.
      score: 0.2521
```

Mem0 не хранит текст дословно: он извлекает из него факт и переформулирует
(здесь — на английский). Поиск по русскому запросу при этом работает.

`smoke_test.py` — тот же сценарий с сырым JSON-выводом.

Проверка, что сервер отвечает по MCP (Streamable HTTP требует оба Accept-типа):

```bash
curl -s -X POST http://localhost:8081/mcp \
  -H 'Content-Type: application/json' \
  -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

## Подключение к агенту AI Studio

URL сервера: `http://<внешний-IP-VM>:8081/mcp`, транспорт Streamable HTTP, без авторизации.
Порт 8081 должен быть открыт в security group VM.
