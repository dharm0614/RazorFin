"""End-to-end connectivity test for PostgreSQL, Redis, and Pinecone."""

from __future__ import annotations

import asyncio
import sys
import time
from typing import Final

from sqlalchemy import text

from backend.app.database import engine
from backend.app.pinecone_client import VECTOR_DIMENSION, get_index
from backend.app.pinecone_client import _random_vector as pinecone_random_vector
from backend.app.redis_client import (
    FILING_PROCESSING_QUEUE,
    _cleanup_queue,
    _pop_test_message,
    _push_test_message,
    _test_payload,
    close_redis,
    get_redis,
)

CONNECTION_TEST_VECTOR_ID: Final[str] = "connection-test-001"
CONNECTION_TEST_NAMESPACE: Final[str] = "razorfin-connection-test"
CONNECTION_TEST_TICKER: Final[str] = "CONNECTION-TEST"


async def test_postgresql() -> bool:
    """Step 1: SELECT 1 and count public schema tables."""
    print("Step 1 — PostgreSQL")
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))

            result = await conn.execute(
                text(
                    """
                    SELECT COUNT(*)
                    FROM information_schema.tables
                    WHERE table_schema = 'public'
                      AND table_type = 'BASE TABLE'
                    """
                )
            )
            table_count = result.scalar_one()

        print(f"✓ PostgreSQL success: SELECT 1 OK, {table_count} table(s) in public schema")
        return True
    except Exception as exc:
        print(f"✗ PostgreSQL failed: {exc!r}")
        return False


async def test_redis() -> bool:
    """Step 2: PING and push/pop on FILING_PROCESSING_QUEUE."""
    print("\nStep 2 — Redis")
    redis = get_redis()
    queue_name = FILING_PROCESSING_QUEUE
    payload = _test_payload(queue_name)

    try:
        pong = await redis.ping()
        if not pong:
            print("✗ Redis failed: PING did not return True")
            return False

        pushed = await _push_test_message(redis, queue_name)
        popped = await _pop_test_message(redis, queue_name)

        if popped != pushed:
            await _cleanup_queue(redis, queue_name, payload)
            print(
                "✗ Redis failed: pop mismatch on "
                f"{queue_name!r} (expected message to match pushed payload)"
            )
            return False

        print(
            f"✓ Redis success: PING OK, push/pop OK on {queue_name!r}"
        )
        return True
    except Exception as exc:
        print(f"✗ Redis failed: {exc!r}")
        try:
            await _cleanup_queue(redis, queue_name, payload)
        except Exception:
            pass
        return False


def _test_pinecone_sync() -> bool:
    """Step 3 (sync): upsert, query, delete connection-test vector."""
    index = get_index()
    vector_id = CONNECTION_TEST_VECTOR_ID
    namespace = CONNECTION_TEST_NAMESPACE
    metadata = {"ticker": CONNECTION_TEST_TICKER}
    upsert_vector = pinecone_random_vector()
    query_vector = pinecone_random_vector()

    try:
        response = index.upsert(
            vectors=[(vector_id, upsert_vector, metadata)],
            namespace=namespace,
        )
        upserted = getattr(response, "upserted_count", None)
        if upserted is not None and upserted < 1:
            print(
                f"✗ Pinecone failed: upserted_count={upserted}, expected at least 1"
            )
            return False
    except Exception as exc:
        print(f"✗ Pinecone failed: {exc!r}")
        return False

    time.sleep(2)

    try:
        results = index.query(
            vector=query_vector,
            top_k=5,
            namespace=namespace,
            filter={"ticker": {"$eq": CONNECTION_TEST_TICKER}},
            include_metadata=True,
        )
        matches = results.matches or []
        found = any(match.id == vector_id for match in matches)
        if not matches or not found:
            print(
                "✗ Pinecone failed: query did not return connection-test vector "
                f"(matches={len(matches)})"
            )
            try:
                index.delete(ids=[vector_id], namespace=namespace)
            except Exception:
                pass
            return False
    except Exception as exc:
        print(f"✗ Pinecone failed: {exc!r}")
        try:
            index.delete(ids=[vector_id], namespace=namespace)
        except Exception:
            pass
        return False

    try:
        index.delete(ids=[vector_id], namespace=namespace)
    except Exception as exc:
        print(f"✗ Pinecone failed during cleanup delete: {exc!r}")
        return False

    print(
        f"✓ Pinecone success: upsert/query/delete OK "
        f"({VECTOR_DIMENSION} dims, ticker={CONNECTION_TEST_TICKER!r})"
    )
    return True


async def test_pinecone() -> bool:
    """Step 3: run Pinecone SDK calls in a worker thread."""
    print("\nStep 3 — Pinecone")
    try:
        return await asyncio.to_thread(_test_pinecone_sync)
    except Exception as exc:
        print(f"✗ Pinecone failed: {exc!r}")
        return False


async def main() -> None:
    """Run all connection tests in sequence and print a final summary."""
    print("RazorFin — connection test suite\n" + "=" * 40 + "\n")

    postgres_ok = await test_postgresql()
    redis_ok = await test_redis()
    pinecone_ok = await test_pinecone()

    await close_redis()
    await engine.dispose()

    print("\n" + "=" * 40)
    print("Step 4 — Summary\n")

    results = {
        "PostgreSQL": postgres_ok,
        "Redis": redis_ok,
        "Pinecone": pinecone_ok,
    }

    for name, passed in results.items():
        status = "PASSED" if passed else "FAILED"
        symbol = "✓" if passed else "✗"
        print(f"  {symbol} {name}: {status}")

    if all(results.values()):
        print("\nALL SYSTEMS CONNECTED AND READY")
    else:
        failed = [name for name, ok in results.items() if not ok]
        print(f"\n✗ Connection test incomplete. Failed: {', '.join(failed)}")
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
