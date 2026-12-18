"""Контрольная проверка: извлечение НОВОГО факта через YandexGPT (без маски дедупа)."""

import json
import os

from openai import OpenAI  # noqa: F401
from openai.resources.embeddings import Embeddings as _Embeddings

_orig = _Embeddings.create


def _patched(self, *args, **kwargs):
    kwargs.setdefault("encoding_format", "float")
    kwargs.pop("dimensions", None)
    return _orig(self, *args, **kwargs)


_Embeddings.create = _patched

KEY = os.environ["AI_STUDIO_API_KEY"]
FOLDER = os.environ["AI_STUDIO_FOLDER_ID"]
BASE_URL = "https://llm.api.cloud.yandex.net/v1"

from mem0 import Memory

config = {
    "llm": {"provider": "openai", "config": {
        "model": f"gpt://{FOLDER}/yandexgpt/latest", "openai_base_url": BASE_URL, "api_key": KEY}},
    "embedder": {"provider": "openai", "config": {
        "model": f"emb://{FOLDER}/text-search-doc/latest", "openai_base_url": BASE_URL, "api_key": KEY}},
    "vector_store": {"provider": "pgvector", "config": {
        "user": "mem0", "password": "mem0pass", "host": "db", "port": 5432,
        "dbname": "mem0", "embedding_model_dims": 256}},
}

m = Memory.from_config(config)

NEW_FACT = "Меня зовут Алекс, я работаю в банке, но хочу перейти в издательство"
print(f"add НОВЫЙ факт: {NEW_FACT}")
res = m.add(NEW_FACT, user_id="ai-studio-demo-user")
print("add ->", json.dumps(res, ensure_ascii=False))
if res.get("results"):
    print(">>> Извлечение YandexGPT внутри mem0 РАБОТАЕТ: факт(ы) извлечены и сохранены")
else:
    print(">>> extraction вернул пусто (либо дедуп, либо провал JSON)")

print("\nsearch: Где хочет работать пользователь?")
found = m.search("Где хочет работать пользователь?", filters={"user_id": "ai-studio-demo-user"})
for r in found.get("results", []):
    print(f"  → {r['memory']}  (score {r['score']:.3f})")
