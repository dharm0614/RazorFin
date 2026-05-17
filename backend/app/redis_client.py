"""Upstash Redis connection pool and arq job queue names for RazorFin."""

from __future__ import annotations

import asyncio
import os
import sys
import time
from pathlib import Path
from typing import Final, Optional

from dotenv import load_dotenv
from redis.asyncio import ConnectionPool, Redis

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(_PROJECT_ROOT / ".env")

REDIS_URL = os.getenv("REDIS_URL", "").strip()
if not REDIS_URL:
    raise RuntimeError("REDIS_URL is not set. Add it to your .env file.")

# arq workers listen on these sorted-set queue keys (ZADD / ZPOPMIN pattern)
FILING_PROCESSING_QUEUE: Final[str] = "razorfin:queue:filing_processing"
ALERT_DELIVERY_QUEUE: Final[str] = "razorfin:queue:alert_delivery"
EMBEDDING_GENERATION_QUEUE: Final[str] = "razorfin:queue:embedding_generation"

ALL_QUEUES: Final[tuple[str, ...]] = (
    FILING_PROCESSING_QUEUE,
    ALERT_DELIVERY_QUEUE,
    EMBEDDING_GENERATION_QUEUE,
)

_POOL_MAX_CONNECTIONS = 20
_TEST_MESSAGE_PREFIX = b"razorfin:test:"

_pool: Optional[ConnectionPool] = None
_redis: Optional[Redis] = None


def _create_pool() -> ConnectionPool:
    return ConnectionPool.from_url(
        REDIS_URL,
        max_connections=_POOL_MAX_CONNECTIONS,
        decode_responses=False,
        socket_connect_timeout=10,
        socket_timeout=10,
        health_check_interval=30,
        retry_on_timeout=True,
    )


def get_redis() -> Redis:
    """Return a shared async Redis client backed by a connection pool."""
    global _pool, _redis
    if _redis is None:
        _pool = _create_pool()
        _redis = Redis(connection_pool=_pool)
    return _redis


async def close_redis() -> None:
    """Close the shared client and disconnect the pool (call on app shutdown)."""
    global _pool, _redis
    if _redis is not None:
        await _redis.aclose()
        _redis = None
    if _pool is not None:
        await _pool.disconnect()
        _pool = None


def _test_payload(queue_name: str) -> bytes:
    return _TEST_MESSAGE_PREFIX + queue_name.encode()


async def _push_test_message(redis: Redis, queue_name: str) -> bytes:
    """Push a test member onto an arq-compatible sorted-set queue."""
    payload = _test_payload(queue_name)
    score = time.time()
    await redis.zadd(queue_name, {payload: score})
    return payload


async def _pop_test_message(redis: Redis, queue_name: str) -> Optional[bytes]:
    """Pop the lowest-scored member from the queue (matches arq dequeue order)."""
    result = await redis.zpopmin(queue_name, count=1)
    if not result:
        return None
    member, _score = result[0]
    return member


async def _cleanup_queue(redis: Redis, queue_name: str, payload: bytes) -> None:
    """Remove test data if push/pop left anything behind."""
    await redis.zrem(queue_name, payload)
    await redis.delete(f"{queue_name}:razorfin_test")


async def test_redis() -> bool:
    """
    Verify Redis connectivity and read/write on each job queue.

    Uses sorted-set push/pop (same structure arq workers use).
    """
    redis = get_redis()
    all_ok = True

    try:
        pong = await redis.ping()
        if not pong:
            print("✗ Redis PING did not return True")
            return False
        print("✓ Redis PING successful\n")
    except Exception as exc:
        print(f"✗ Redis connection failed: {exc}")
        return False

    for queue_name in ALL_QUEUES:
        payload = _test_payload(queue_name)
        try:
            pushed = await _push_test_message(redis, queue_name)
            popped = await _pop_test_message(redis, queue_name)

            if popped != pushed:
                print(f"✗ {queue_name}: pop mismatch (expected test payload)")
                all_ok = False
                await _cleanup_queue(redis, queue_name, payload)
                continue

            print(f"✓ {queue_name}: push/pop OK")
        except Exception as exc:
            print(f"✗ {queue_name}: {exc}")
            all_ok = False
            try:
                await _cleanup_queue(redis, queue_name, payload)
            except Exception:
                pass

    return all_ok


async def _run_test() -> None:
    success = await test_redis()
    await close_redis()
    if success:
        print("\n✓ All Redis queues verified")
    else:
        print("\n✗ Redis queue verification failed")
        sys.exit(1)


def main() -> None:
    """Entry point: python -m backend.app.redis_client"""
    asyncio.run(_run_test())


if __name__ == "__main__":
    main()
