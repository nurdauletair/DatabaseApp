"""Store verified RAG responses as JSON in the optional TLS Redis cache."""
import hashlib
import json
from functools import lru_cache

import redis
from django.conf import settings


@lru_cache(maxsize=2)
def redis_client(url):
    if not url.startswith("rediss://"):
        raise ValueError("Redis cache requires TLS.")
    return redis.Redis.from_url(url, socket_connect_timeout=3, socket_timeout=3)


def answer_key(question, context, instructions):
    payload = [settings.DATABASES["default"]["HOST"], settings.OPENAI_MODEL,
               instructions, question, context]
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    return "databaseapp:rag:v1:" + digest


def read_answer(key):
    if not settings.RAG_REDIS_URL:
        return None
    try:
        data = redis_client(settings.RAG_REDIS_URL).get(key)
        return json.loads(data) if data else None
    except (redis.RedisError, ValueError):
        return None


def write_answer(key, result):
    if not settings.RAG_REDIS_URL:
        return
    try:
        redis_client(settings.RAG_REDIS_URL).set(key, json.dumps(result), ex=86400)
    except (redis.RedisError, ValueError):
        pass
