"""Проверка гипотезы: mem0 OSS + LLM и эмбеддинги AI Studio + pgvector.

Скрипт сам:
1. Определяет реальную размерность эмбеддингов AI Studio (живым запросом).
2. Проверяет, что YandexGPT отдаёт валидный JSON на response_format=json_object.
3. Собирает mem0 с этой размерностью, сохраняет факт и ищет по нему.
"""

import json
import os
import sys

from openai import OpenAI

# AI Studio не поддерживает encoding_format=base64 (дефолт свежего openai-клиента).
# Патчим метод создания эмбеддингов, чтобы и наш пробник, и внутренний embedder
# mem0 всегда просили "float".
from openai.resources.embeddings import Embeddings as _Embeddings

_orig_embeddings_create = _Embeddings.create


def _patched_embeddings_create(self, *args, **kwargs):
    kwargs.setdefault("encoding_format", "float")
    # AI Studio не поддерживает запрос произвольной размерности (dimensions).
    kwargs.pop("dimensions", None)
    return _orig_embeddings_create(self, *args, **kwargs)


_Embeddings.create = _patched_embeddings_create

KEY = os.environ["AI_STUDIO_API_KEY"]
FOLDER = os.environ["AI_STUDIO_FOLDER_ID"]
BASE_URL = "https://llm.api.cloud.yandex.net/v1"

EMB_MODEL = f"emb://{FOLDER}/text-search-doc/latest"
LLM_MODEL = f"gpt://{FOLDER}/yandexgpt/latest"

FACT = "Пользователь предпочитает Python и FastAPI"
QUERY = "Какой backend-стек предпочитает пользователь?"


def probe_embeddings(client: OpenAI) -> int:
    print("=" * 60)
    print("[1] Проверка эмбеддингов AI Studio (OpenAI-совместимость)")
    r = client.embeddings.create(model=EMB_MODEL, input=FACT, encoding_format="float")
    dims = len(r.data[0].embedding)
    print(f"    OK: формат OpenAI принят, размерность = {dims}")
    print(f"    первые 4 значения: {r.data[0].embedding[:4]}")
    return dims


def probe_llm_json(client: OpenAI) -> bool:
    print("=" * 60)
    print("[2] Проверка YandexGPT: response_format=json_object")
    try:
        r = client.chat.completions.create(
            model=LLM_MODEL,
            messages=[
                {"role": "system", "content": "Отвечай только валидным JSON."},
                {"role": "user", "content": 'Верни JSON вида {"facts": ["факт1", "факт2"]} '
                                            "с фактами из фразы: " + FACT},
            ],
            response_format={"type": "json_object"},
        )
        content = r.choices[0].message.content
        print(f"    сырой ответ: {content!r}")
        parsed = json.loads(content)
        print(f"    OK: валидный JSON, ключи = {list(parsed)}")
        return True
    except Exception as e:
        print(f"    ПРОБЛЕМА: {type(e).__name__}: {e}")
        print("    (mem0 использует json_object для извлечения фактов — это критично)")
        return False


def test_mem0(dims: int) -> None:
    print("=" * 60)
    print(f"[3] mem0 OSS: pgvector + эмбеддинги/LLM AI Studio (dims={dims})")
    from mem0 import Memory

    config = {
        "llm": {
            "provider": "openai",
            "config": {
                "model": LLM_MODEL,
                "openai_base_url": BASE_URL,
                "api_key": KEY,
            },
        },
        "embedder": {
            "provider": "openai",
            "config": {
                "model": EMB_MODEL,
                "openai_base_url": BASE_URL,
                "api_key": KEY,
            },
        },
        "vector_store": {
            "provider": "pgvector",
            "config": {
                "user": "mem0",
                "password": "mem0pass",
                "host": "db",
                "port": 5432,
                "dbname": "mem0",
                "embedding_model_dims": dims,
            },
        },
    }

    m = Memory.from_config(config)
    print("    Memory собран, добавляю факт...")
    add_res = m.add(FACT, user_id="ai-studio-demo-user")
    print(f"    add -> {json.dumps(add_res, ensure_ascii=False)}")

    print("    ищу по запросу...")
    found = m.search(QUERY, filters={"user_id": "ai-studio-demo-user"})
    print(f"    search -> {json.dumps(found, ensure_ascii=False)}")

    results = found.get("results", found) if isinstance(found, dict) else found
    if results:
        print("    РЕЗУЛЬТАТ: память сохранена и найдена через AI Studio ✓")
    else:
        print("    РЕЗУЛЬТАТ: поиск пуст — см. вывод выше")


def main() -> None:
    client = OpenAI(api_key=KEY, base_url=BASE_URL)
    dims = probe_embeddings(client)
    json_ok = probe_llm_json(client)
    if not json_ok:
        print("\nВНИМАНИE: JSON-режим не подтверждён, mem0 может не извлечь факты.")
    try:
        test_mem0(dims)
    except Exception as e:
        import traceback
        print("=" * 60)
        print(f"mem0 упал: {type(e).__name__}: {e}")
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
