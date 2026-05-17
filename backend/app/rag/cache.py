"""Semantic RAG response cache in Redis (cosine similarity on question embeddings)."""

from __future__ import annotations

import json
import uuid
from typing import Any, Optional

import numpy as np

from backend.app.redis_client import get_redis

CACHE_PREFIX = "razorfin:rag:cache"
SIMILARITY_THRESHOLD = 0.92


def _index_key(ticker: str) -> str:
    return f"{CACHE_PREFIX}:{ticker}:index"


def _entry_key(ticker: str, entry_id: str) -> str:
    return f"{CACHE_PREFIX}:{ticker}:{entry_id}"


def _vector_key(ticker: str, entry_id: str) -> str:
    return f"{CACHE_PREFIX}:{ticker}:{entry_id}:vector"


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    va = np.asarray(a, dtype=np.float64)
    vb = np.asarray(b, dtype=np.float64)
    denom = np.linalg.norm(va) * np.linalg.norm(vb)
    if denom == 0:
        return 0.0
    return float(np.dot(va, vb) / denom)


async def get_cached_response(
    question_vector: list[float],
    ticker: str,
) -> Optional[dict[str, Any]]:
    """
    Return a cached RAG response if a prior question vector is >= 0.92 similar.
    """
    redis = get_redis()
    index_key = _index_key(ticker)
    entry_ids = await redis.smembers(index_key)
    if not entry_ids:
        return None

    best_score = -1.0
    best_entry_id: Optional[bytes] = None

    for raw_id in entry_ids:
        entry_id = raw_id.decode() if isinstance(raw_id, bytes) else str(raw_id)
        raw_vector = await redis.get(_vector_key(ticker, entry_id))
        if not raw_vector:
            continue
        cached_vector = json.loads(raw_vector)
        score = _cosine_similarity(question_vector, cached_vector)
        if score > best_score:
            best_score = score
            best_entry_id = entry_id.encode() if isinstance(entry_id, str) else entry_id

    if best_entry_id is None or best_score < SIMILARITY_THRESHOLD:
        return None

    entry_id_str = (
        best_entry_id.decode() if isinstance(best_entry_id, bytes) else best_entry_id
    )
    raw_response = await redis.get(_entry_key(ticker, entry_id_str))
    if not raw_response:
        return None

    response = json.loads(raw_response)
    response["from_cache"] = True
    response["cache_similarity"] = best_score
    return response


async def cache_response(
    question: str,
    question_vector: list[float],
    ticker: str,
    response: dict[str, Any],
) -> str:
    """
    Store a RAG response and its question embedding (no TTL — invalidated by filing date).
    Returns the cache entry id.
    """
    redis = get_redis()
    entry_id = str(uuid.uuid4())
    payload = {**response, "cached_question": question}
    await redis.set(_entry_key(ticker, entry_id), json.dumps(payload))
    await redis.set(_vector_key(ticker, entry_id), json.dumps(question_vector))
    await redis.sadd(_index_key(ticker), entry_id)
    return entry_id


async def invalidate_cache(ticker: str) -> int:
    """Delete all cached RAG responses for a ticker. Returns number of entries removed."""
    redis = get_redis()
    index_key = _index_key(ticker)
    entry_ids = await redis.smembers(index_key)
    if not entry_ids:
        return 0

    removed = 0
    for raw_id in entry_ids:
        entry_id = raw_id.decode() if isinstance(raw_id, bytes) else str(raw_id)
        await redis.delete(_entry_key(ticker, entry_id))
        await redis.delete(_vector_key(ticker, entry_id))
        removed += 1

    await redis.delete(index_key)
    return removed
