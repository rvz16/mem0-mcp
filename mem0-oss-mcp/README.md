# Mem0 OSS MCP + Telegram-бот

Про сценарии использования Mem0, устройство MCP-контракта и пример подключения из Python
см. [developer cookbook](../README.md). Эта страница посвящена развёртыванию стенда.

Этот стенд запускает открытый Mem0 (`mem0ai`). MCP-сервер предоставляет агенту два
инструмента для долговременной памяти: `add_memory` и `search_memories`. LLM работает
через бесплатную NVIDIA Nemotron 3 Super модель OpenRouter; эмбеддинги считаются локально FastEmbed; векторы
хранятся в PostgreSQL с расширением pgvector. Telegram-бот подключает к этим инструментам
одного агента.

В исходной постановке также приведён шаблон [coleam00/mcp-mem0](https://github.com/coleam00/mcp-mem0).
Здесь сделан собственный минимальный сервер на FastMCP с тем же OSS-пакетом Mem0:
так проще использовать Streamable HTTP и оставить только два нужных инструмента.

## Что понадобится

- Docker Engine и Docker Compose plugin (локально подойдут Docker Desktop или Colima; для
  VM нужен Linux);
- OpenRouter API key;
- токен Telegram-бота от `@BotFather` (нужен только для бота).

Для OpenRouter создайте ключ в [панели API Keys](https://openrouter.ai/keys). В `.env`
сохраняется только ключ; в этом демо используется бесплатная модель
`nvidia/nemotron-3-super-120b-a12b:free`.
В демо закреплена бесплатная `nvidia/nemotron-3-super-120b-a12b:free`, которая поддерживает
tool calling и структурированный JSON. Бесплатные endpoints ограничены по нагрузке, поэтому
иногда запросы могут временно не пройти.

Мультиязычная модель FastEmbed создаёт векторы размерности 384. При первом старте она
скачивается в Docker volume, а последующие запуски используют локальный кэш.

## Установка и запуск MCP

### Локально

В локальной копии проекта перейдите в каталог `mem0-oss-mcp`. При первом запуске создайте
`.env` по шаблону и внесите OpenRouter API key. Создать ключ можно в
[панели OpenRouter](https://openrouter.ai/keys):

```bash
cp -n .env.example .env
nano .env
chmod 600 .env
```

В новом `.env` укажите `OPENROUTER_API_KEY` и задайте длинный случайный пароль
`POSTGRES_PASSWORD`. Для бота также заполните `TELEGRAM_BOT_TOKEN` и `TELEGRAM_ALLOWED_USER_IDS`.
Если `.env` уже есть, сохраните текущие настройки.
Затем поднимите локальные сервисы:

```bash
docker compose up -d --build
docker compose ps
```

Локальный адрес MCP: `http://localhost:8081/mcp`. Продолжите с [проверкой](#проверка-сохранения-и-поиска).

### На VM

Из корня репозитория скопируйте каталог на VM без локального `.env` и кэша Python.
Замените `user@vm-host` на имя пользователя и адрес VM или SSH-алиас.

```bash
rsync -av --exclude='.env' --exclude='__pycache__' mem0-oss-mcp/ user@vm-host:~/mem0-oss-mcp/
ssh user@vm-host
cd ~/mem0-oss-mcp
cp -n .env.example .env
nano .env
chmod 600 .env
```

Заполните `OPENROUTER_API_KEY` и `POSTGRES_PASSWORD`. Ключ вставляйте прямо на VM,
не отправляйте его в чат и не добавляйте `.env` в Git.

Запустите сервер и базу данных:

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f mem0-mcp
```

MCP доступен на `http://<внешний-IP-VM>:8081/mcp` по Streamable HTTP. Порт 8081 должен
быть уже доступен клиенту через сетевые правила VM. Этот минимальный пример не добавляет
авторизацию, поэтому используйте его в доверенной тестовой сети и не публикуйте endpoint
в открытый интернет. Пароль PostgreSQL замените на длинный случайный.

## Проверка сохранения и поиска

Команда ниже отправит запросы реальному MCP-серверу и OpenRouter: сохранит тестовый факт,
затем найдёт его смысловым поиском.

```bash
docker compose exec mem0-mcp python smoke.py
```

Проверить только MCP-соединение и список инструментов, без вызова OpenRouter:

```bash
docker compose exec mem0-mcp python smoke.py --list-only
```

После первого сохранения проверить чтение ранее записанного факта, не создавая дубликат:

```bash
docker compose exec mem0-mcp python smoke.py --search-only
```

В выводе должны быть инструменты `add_memory`, `search_memories` и результат поиска по
вопросу «Какой backend-стек предпочитает пользователь?». Mem0 может переформулировать
сохранённый факт, поэтому ответ не обязан совпадать с исходным текстом дословно.

Данные PostgreSQL сохраняются в Docker volume `mem0_pgdata`. Обычный `docker compose down`
его не удаляет. Команда `docker compose down -v` удалит базу и все сохранённые воспоминания.

## Запуск Telegram-бота

Впишите `TELEGRAM_BOT_TOKEN` и свой числовой `TELEGRAM_ALLOWED_USER_IDS` в тот же `.env`
файл. Токен выдаёт [@BotFather](https://t.me/BotFather): откройте его, отправьте `/mybots`,
выберите своего бота и откройте `API Token` (если создаёте нового, используйте `/newbot`).
Ссылка `t.me/<имя_бота>` сама по себе токеном не является. Узнать свой Telegram ID можно,
например, у `@userinfobot`. Без ID в списке бот откажет всем пользователям. Бот использует
тот же MCP-сервер и OpenRouter:

```bash
docker compose --profile bot up -d --build
docker compose logs -f telegram-bot
```

Откройте своего бота в Telegram и отправьте `/start`. Например, напишите:

```text
Запомни, что я предпочитаю Python и FastAPI.
```

Затем спросите:

```text
Какой backend-стек я предпочитаю?
```

Агент сам выбирает инструменты памяти по ситуации. `/reset` удаляет только краткую
историю диалога процесса бота; долговременные воспоминания в PostgreSQL остаются.
В демо у разрешённых пользователей один общий `MEM0_USER_ID`. Добавляйте в allowlist
только людей, которым можно читать и пополнять эту общую память.

Остановить сервисы:

```bash
docker compose --profile bot down
```

## Устройство проекта

- `server.py` — два MCP-инструмента, Mem0 OSS, OpenRouter, локальный FastEmbed и pgvector;
- `compose.yaml` — PostgreSQL + MCP; Telegram-бот подключается профилем `bot`;
- `telegram-bot/bot.py` — один Telegram-бот и один агент с вызовом MCP-инструментов;
- `smoke.py` — ручная проверка полного сценария сохранения и поиска.

Это демонстрационный стенд. Для реального сервиса добавьте аутентификацию MCP,
изоляцию памяти по Telegram-пользователю, секрет-хранилище и контроль доступа к базе.
