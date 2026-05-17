"""Pinecone vector index client for RazorFin filing embeddings."""

from __future__ import annotations

import os
import random
import sys
import time
from pathlib import Path
from typing import Final, Optional

from dotenv import load_dotenv
from pinecone import Pinecone, ServerlessSpec
from pinecone.index import Index

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(_PROJECT_ROOT / ".env")

PINECONE_API_KEY = os.getenv("PINECONE_API_KEY", "").strip()
PINECONE_HOST = os.getenv("PINECONE_HOST", "").strip()
PINECONE_INDEX_NAME = os.getenv("PINECONE_INDEX", "razorfin-filings").strip()

if not PINECONE_API_KEY:
    raise RuntimeError("PINECONE_API_KEY is not set. Add it to your .env file.")
if not PINECONE_HOST:
    raise RuntimeError("PINECONE_HOST is not set. Add it to your .env file.")

# voyage-finance-2 outputs 1024-dimensional vectors (fixed; no output_dimension).
VECTOR_DIMENSION: Final[int] = int(os.getenv("PINECONE_DIMENSION", "1024"))
TEST_VECTOR_ID: Final[str] = "test-chunk-001"
TEST_NAMESPACE: Final[str] = "razorfin-test"

_pinecone_client: Optional[Pinecone] = None
_index: Optional[Index] = None


def _normalize_host(host: str) -> str:
    """Strip scheme/trailing slash so Pinecone accepts the data-plane host."""
    normalized = host.strip()
    if normalized.startswith("https://"):
        normalized = normalized[len("https://") :]
    elif normalized.startswith("http://"):
        normalized = normalized[len("http://") :]
    return normalized.rstrip("/")


def get_pinecone_client() -> Pinecone:
    """Return a shared Pinecone control/data plane client."""
    global _pinecone_client
    if _pinecone_client is None:
        _pinecone_client = Pinecone(api_key=PINECONE_API_KEY)
    return _pinecone_client


def get_index() -> Index:
    """Return the configured ``razorfin-filings`` index (cached)."""
    global _index
    if _index is None:
        host = _normalize_host(PINECONE_HOST)
        _index = get_pinecone_client().index(
            name=PINECONE_INDEX_NAME,
            host=host,
        )
    return _index


def _reset_index_cache() -> None:
    global _index
    _index = None


def ensure_embedding_index() -> str:
    """
    Ensure the Pinecone index dimension matches voyage-finance-2 (1024).

    If the index is empty and has the wrong dimension, delete and recreate it.
    Returns the index host (update PINECONE_HOST in .env if it changed).
    """
    pc = get_pinecone_client()
    desc = pc.describe_index(PINECONE_INDEX_NAME)
    if desc.dimension == VECTOR_DIMENSION:
        return desc.host or PINECONE_HOST

    stats = get_index().describe_index_stats()
    vector_count = stats.total_vector_count or 0
    if vector_count > 0:
        raise RuntimeError(
            f"Index {PINECONE_INDEX_NAME!r} has dimension {desc.dimension} but "
            f"voyage-finance-2 needs {VECTOR_DIMENSION}. Index has {vector_count} "
            "vectors — delete manually or pick a 1536-dim embedding model."
        )

    print(
        f"Recreating empty index {PINECONE_INDEX_NAME!r}: "
        f"{desc.dimension} → {VECTOR_DIMENSION} dims"
    )
    pc.delete_index(PINECONE_INDEX_NAME)
    # Wait until deletion completes
    for _ in range(30):
        try:
            pc.describe_index(PINECONE_INDEX_NAME)
            time.sleep(2)
        except Exception:
            break

    serverless = desc.spec.serverless if desc.spec else None
    cloud = serverless.cloud if serverless else "aws"
    region = serverless.region if serverless else "us-east-1"
    pc.create_index(
        name=PINECONE_INDEX_NAME,
        dimension=VECTOR_DIMENSION,
        metric=desc.metric or "cosine",
        spec=ServerlessSpec(cloud=cloud, region=region),
    )
    for _ in range(60):
        new_desc = pc.describe_index(PINECONE_INDEX_NAME)
        if new_desc.status and new_desc.status.ready:
            _reset_index_cache()
            host = new_desc.host or ""
            print(f"Index ready. Update .env: PINECONE_HOST={host}")
            return host
        time.sleep(2)

    raise RuntimeError(f"Timed out waiting for index {PINECONE_INDEX_NAME!r} to become ready")


def _random_vector(dimension: int = VECTOR_DIMENSION) -> list[float]:
    """Build a random dense vector for query smoke tests."""
    return [random.uniform(-1.0, 1.0) for _ in range(dimension)]


def _test_metadata() -> dict[str, str]:
    return {
        "ticker": "TEST",
        "filing_type": "10-Q",
        "section_name": "test",
        "chunk_id": TEST_VECTOR_ID,
    }


def test_pinecone() -> bool:
    """
    Upsert, query (with metadata filter), and delete a test vector.

    Returns True if all three steps succeed.
    """
    index = get_index()
    upsert_vector = _random_vector()
    query_vector = _random_vector()
    metadata = _test_metadata()
    all_ok = True

    # Step 1: upsert
    try:
        response = index.upsert(
            vectors=[
                (
                    TEST_VECTOR_ID,
                    upsert_vector,
                    metadata,
                )
            ],
            namespace=TEST_NAMESPACE,
        )
        upserted = getattr(response, "upserted_count", None)
        if upserted is not None and upserted < 1:
            print(f"✗ Upsert: expected at least 1 vector, got upserted_count={upserted}")
            all_ok = False
        else:
            print(
                f"✓ Upsert: vector {TEST_VECTOR_ID!r} "
                f"({VECTOR_DIMENSION} dims, namespace={TEST_NAMESPACE!r})"
            )
    except Exception as exc:
        print(f"✗ Upsert failed: {exc}")
        all_ok = False

    # Brief pause so the vector is searchable (eventual consistency)
    time.sleep(2)

    # Step 2: query with ticker filter
    try:
        results = index.query(
            vector=query_vector,
            top_k=5,
            namespace=TEST_NAMESPACE,
            filter={"ticker": {"$eq": "TEST"}},
            include_metadata=True,
        )
        matches = results.matches or []
        found_test = any(match.id == TEST_VECTOR_ID for match in matches)
        if not matches:
            print("✗ Query: no results returned for ticker=TEST filter")
            all_ok = False
        elif not found_test:
            print(
                f"✗ Query: {len(matches)} result(s) but test vector "
                f"{TEST_VECTOR_ID!r} not in matches"
            )
            all_ok = False
        else:
            print(
                f"✓ Query: {len(matches)} result(s), "
                f"test vector {TEST_VECTOR_ID!r} found (ticker=TEST)"
            )
    except Exception as exc:
        print(f"✗ Query failed: {exc}")
        all_ok = False

    # Step 3: delete test vector
    try:
        index.delete(ids=[TEST_VECTOR_ID], namespace=TEST_NAMESPACE)
        print(f"✓ Delete: removed vector {TEST_VECTOR_ID!r}")
    except Exception as exc:
        print(f"✗ Delete failed: {exc}")
        all_ok = False

    return all_ok


def main() -> None:
    """Entry point: python -m backend.app.pinecone_client"""
    print(f"Index: {PINECONE_INDEX_NAME}")
    print(f"Host:  {_normalize_host(PINECONE_HOST)}\n")

    if test_pinecone():
        print("\n✓ Pinecone verification complete")
    else:
        print("\n✗ Pinecone verification failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
