# Mem0 + AI Studio — разбор по ближайшим планам

Дата: 2026-07-24. Источники: исходники mem0 OSS (`mem0/memory/main.py`, v3-пайплайн),
docs.mem0.ai, документация AI Studio, карточка YC Marketplace.

---

## 1. Внутренняя механика mem0

Mem0 — это **слой памяти поверх LLM + векторной БД**, а не отдельная модель. При каждом
`add_memory` он не пишет текст дословно, а прогоняет его через LLM и решает, что
сохранить/обновить/удалить. Пайплайн `add` (по `_add_to_vector_store`):

1. **Контекст**: подтягивает последние ~10 сообщений сессии.
2. **Поиск похожего**: эмбеддит входящее сообщение и ищет top-10 уже существующих
   воспоминаний в векторной БД (чтобы не плодить дубли).
3. **Извлечение фактов (вызов LLM #1)**: системный промпт `ADDITIVE_EXTRACTION_PROMPT`
   + существующие воспоминания + новые сообщения → LLM возвращает JSON со списком
   атомарных фактов. Именно здесь «Пользователь работает в банке, но хочет перейти в издательство»
   превращается в нормализованный факт (и переписывается на английский — это делает LLM,
   не сам mem0).
4. **Эмбеддинг фактов**: каждый факт векторизуется (batch).
5. **Дедуп по хэшу**: md5 текста факта сверяется с существующими — повторный запуск того
   же факта не создаёт новую запись.
6. **Запись**: вектор + payload (`data`, `hash`, `created_at`, `user_id`, лемматизация для
   BM25) кладутся в векторную БД. Сообщения сохраняются в историю.

Событийная модель: у каждой операции есть `event` — **ADD / UPDATE / DELETE**. Если новый
факт противоречит старому (сменил работу), LLM помечает старую запись на UPDATE/DELETE.
Отсюда и асинхронный `status: PENDING` в нашем демо: за сохранением стоит реальный вызов
LLM, а не запись в таблицу.

**Что из этого следует:** качество памяти определяется двумя компонентами, которые можно
подменять, — **LLM** (извлечение фактов) и **embedder + vector store** (поиск). На Mem0
Platform они зашиты (OpenAI `gpt-5-mini` + `text-embedding-3-small`), в OSS — свободно
конфигурируются. Это и есть рычаг для пунктов 2 и 4.

---

## 2. Можно ли использовать LLM и векторизацию из AI Studio

> **ПРОВЕРЕНО НА ЖИВЫХ ДАННЫХ (2026-07-24).** Стенд `mem0-oss-test` на VM: mem0 OSS +
> эмбеддинги AI Studio (`text-search-doc`) + YandexGPT + pgvector. Полный цикл add/search
> работает, данные физически лежат в PostgreSQL на VM (таблица `mem0`, `vector(256)`,
> HNSW-индекс). Итоги проверки — в конце раздела.

**Да — но только в self-hosted mem0 (OSS / marketplace), не на Mem0 Platform.** На Platform
модели зашиты и не меняются.

Ключ к интеграции: у AI Studio есть **OpenAI-совместимый endpoint**
`https://llm.api.cloud.yandex.net/v1` — и для чата, и для эмбеддингов. А mem0 позволяет для
LLM и embedder задать provider `openai` с произвольным `base_url`. То есть mem0 «думает»,
что ходит в OpenAI, а на деле — в AI Studio.

### Вариант А — всё в AI Studio (и LLM, и эмбеддинги), хранение в pgvector

Ровно тот гибрид, что был в задаче: векторная БД своя (локальный/managed PostgreSQL с
pgvector), а векторизация — эмбеддингами AI Studio.

```python
config = {
    "llm": {
        "provider": "openai",
        "config": {
            "model": "gpt://<folder_id>/yandexgpt/latest",
            "openai_base_url": "https://llm.api.cloud.yandex.net/v1",
            "api_key": "<AI_STUDIO_API_KEY>",
        },
    },
    "embedder": {
        "provider": "openai",
        "config": {
            "model": "emb://<folder_id>/text-search-doc/latest",
            "openai_base_url": "https://llm.api.cloud.yandex.net/v1",
            "api_key": "<AI_STUDIO_API_KEY>",
            "embedding_dims": 256,
        },
    },
    "vector_store": {
        "provider": "pgvector",
        "config": {
            "user": "mem0", "password": "...", "host": "127.0.0.1", "port": "5432",
            "embedding_model_dims": 256,
        },
    },
}
```

**Критичная деталь — размерность.** Эмбеддинги AI Studio имеют другую размерность, чем
дефолтные 1536 у OpenAI (у Яндекса — 256; **проверить под конкретную модель**). Если не
выставить `embedding_model_dims` в конфиге vector_store под реальное число, mem0 упадёт с
`ValueError: shapes ... not aligned` — это прямо описано в их доке. То есть значения в
embedder и vector_store должны совпадать с фактической размерностью модели AI Studio.

### Что значит «vector store из AI Studio»

Отдельного managed «vector store» как сервиса у AI Studio нет — векторный поиск в экосистеме
YC делается через **Managed Service for PostgreSQL с расширением pgvector**. mem0 умеет с ним
работать «из коробки» (provider `pgvector`). Так что «vector store студии» на практике =
managed PostgreSQL + pgvector в вашем облаке. Гибрид из задачи (pgvector для хранения +
эмбеддинги студии для векторизации) — полностью рабочая и рекомендуемая конфигурация.

### Результаты живой проверки (стенд mem0-oss-test на VM)

**Работает целиком.** Из тестовой фразы YandexGPT извлёк два атомарных факта
(место работы и планы пользователя, его имя), pgvector сохранил их, поиск нашёл
(score 0.73/0.71/0.57). Данные — на русском (в отличие от Platform, который переписывал в
английский), физически в PostgreSQL на VM.

**Три подводных камня, которые пришлось обойти (важно для кукбука):**

1. **Размерность эмбеддингов = 256** (подтвердилось, не 1536). В конфиге vector_store
   обязательно `embedding_model_dims: 256`, иначе mem0 падает с рассогласованием форм.
2. **`encoding_format=base64` не поддерживается.** Свежий openai-клиент по умолчанию просит
   base64 → AI Studio отвечает `400 Base64 encoding format is not supported`. Нужно
   форсировать `encoding_format="float"`. mem0 этот параметр не пробрасывает, поэтому в
   демо-стенде метод `Embeddings.create` пропатчен (monkeypatch).
3. **Параметр `dimensions` не поддерживается.** Если mem0 шлёт `dimensions=N` (когда в
   конфиге embedder задан `embedding_dims`), AI Studio отвечает
   `400 variable embedding size not supported`. Решение: не задавать `embedding_dims` в
   конфиге embedder + на всякий случай вырезать `dimensions` из вызова (в патче).

**Нюанс по JSON-режиму:** прямой пробник `response_format={"type":"json_object"}` с наивным
промптом дал у YandexGPT битый JSON. Но собственный промпт извлечения mem0 + его
fallback-парсер справляются штатно — реальное извлечение фактов работает. То есть проблема
не в mem0, а в качестве json-режима на произвольных промптах; закладываться на «сырой»
json_object от YandexGPT не стоит, но для mem0 это не блокер.

Патчи 2 и 3 — это правки на стороне клиента (наш `mem0_test.py`). В marketplace-продукте
их закрывает вендор; если делать свою обёртку — эти три пункта надо учесть в коде.

---

## 3. MCP-сервер mem0 — получен

**Готово.** Есть два уровня, оба рабочие:

- Наш контейнер на VM: `http://<адрес-VM>:8081/mcp` (Streamable HTTP), инструменты
  `add_memory`, `search_memories`, поверх Mem0 Platform.
- Обёртка в **MCP Hub AI Studio**: сервер `mem0-mcp-init` (`Active`, публичный), Hub выдаёт
  свой HTTPS-эндпоинт и проксирует к нашему серверу. Проверено логами — Hub делает полное
  MCP-рукопожатие и видит оба инструмента.

Способ «через обёртку в MCP Hub» и способ «отдельный MCP» — оба закрыты. Для демо
используется связка VM → MCP Hub → агент.

---

## 4. Что зашито в карточку YC Marketplace `cos-mem0-rest-api-server`

Это **Container Solution** от Yandex Cloud (издатель — Yandex Cloud, тариф Free, платите
только за инфраструктуру). Разворачивается на ВМ через Docker/Docker Compose. Внутри:

- **REST API сервер mem0** на FastAPI, слушает `http://<IP>:8000`, OpenAPI-доки на `/docs`.
- **PostgreSQL + pgvector** — обязательное хранилище векторов.
- **Графовая БД** (опционально): Neo4j / Memgraph / Neptune Analytics / Kuzu.

Эндпоинты REST: `/configure`, `POST|GET /memories`, `POST /memories/search`,
`PUT|DELETE /memories/{id}`, `DELETE /memories`, `POST /reset`.

Требования при развёртывании:
- **OpenAI API ключ** обязателен, кладётся в **Yandex Lockbox** (переменная `YC_OPENAI_KEY`),
  сервисный аккаунт с ролью `lockbox.payloadViewer`.
- **Опция «альтернативный base URL для OpenAI API»** — вот это ключевое: она позволяет
  нацелить продукт не на api.openai.com, а на `https://llm.api.cloud.yandex.net/v1`, то есть
  **на AI Studio**. Это прямой мостик к пункту 2 без написания своего кода.
- Подсеть с интернет-доступом + security group с портом 8000.

Чего в карточке **нет**: конкретных версий mem0 и компонентов — не указаны, надо смотреть
внутрь образа после развёртывания (`docker images` / `pip show mem0ai` в контейнере).

### Marketplace vs наше демо (Platform)

| | Наше демо (Mem0 Platform) | Marketplace (self-hosted OSS) |
|---|---|---|
| `MEM0_API_KEY` | нужен | **не нужен** |
| OpenAI key | не нужен | **обязателен** (Lockbox) |
| Своя БД | нет | PostgreSQL + pgvector |
| Где данные | облако Mem0 (США) → OpenAI | ваш YC → OpenAI (или AI Studio через alt base_url) |
| Смена LLM/embedder | нельзя | можно (в т.ч. на AI Studio) |
| Порт/транспорт | 8081, MCP Streamable HTTP | 8000, REST (нужна MCP-обёртка) |
| Цена | Free tier Mem0 | образ бесплатен, платите за ВМ+PG+токены |

Важно: marketplace-продукт даёт **REST API, а не MCP**. Чтобы подключить его к агенту AI
Studio, поверх REST понадобится MCP-обёртка (наш `server.py` переписать под REST-вызовы к
`:8000` вместо клиента Platform) либо создать MCP-сервер в Hub из шаблона.

---

## Вывод для проекта

Три сценария по нарастанию контроля над данными:

1. **Mem0 Platform** (сделано) — быстрее всего, но данные уходят в облако Mem0 + OpenAI.
   Годится для демо, не годится, если данные нельзя вывозить.
2. **Marketplace self-hosted** — данные остаются в вашем YC, но извлечение фактов всё ещё
   в OpenAI, **если не** переключить alt base_url на AI Studio.
3. **OSS + AI Studio целиком** (LLM + эмбеддинги AI Studio, pgvector в managed PostgreSQL) —
   полностью в контуре YC, ничего не уходит наружу. Максимум работы, максимум контроля;
   главный технический риск — размерность эмбеддингов и валидность JSON от YandexGPT,
   проверяется эмпирически.
