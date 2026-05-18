"""Create all RazorFin PostgreSQL tables (run once for initial setup)."""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import inspect, text

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_ENV_PATH = _PROJECT_ROOT / ".env"


def validate_database_url() -> str:
    """
    Ensure DATABASE_URL uses Railway's public proxy (local dev), not the internal host.
    """
    load_dotenv(_ENV_PATH, override=True)
    database_url = os.getenv("DATABASE_URL", "").strip()

    if not database_url:
        print("✗ DATABASE_URL is missing from .env")
        sys.exit(1)

    if "railway.internal" in database_url:
        print("✗ DATABASE_URL uses the internal Railway host (postgres.railway.internal).")
        print("  Local machines cannot reach that host.")
        print()
        print("  Fix: In Railway → your Postgres service → Connect → Public Network")
        print("  Copy the URL that contains proxy.rlwy.net and set it as DATABASE_URL in .env")
        sys.exit(1)

    if "proxy.rlwy.net" not in database_url:
        print("✗ DATABASE_URL must use Railway's public proxy (hostname contains proxy.rlwy.net).")
        print("  Get it from Railway → Postgres → Connect → Public Network")
        sys.exit(1)

    return database_url


async def ensure_schema_updates() -> None:
    """Apply additive schema changes for columns added after initial deploy."""
    from backend.app.database import engine

    statements = [
        "ALTER TABLE chunks ADD COLUMN IF NOT EXISTS source_type VARCHAR(32) DEFAULT 'filing'",
        "ALTER TABLE chunks ADD COLUMN IF NOT EXISTS transcript_id UUID",
        "ALTER TABLE chunks ADD COLUMN IF NOT EXISTS speaker_name VARCHAR(255)",
        "ALTER TABLE chunks ADD COLUMN IF NOT EXISTS speaker_title VARCHAR(255)",
        "ALTER TABLE chunks ALTER COLUMN filing_id DROP NOT NULL",
        "UPDATE chunks SET source_type = 'filing' WHERE source_type IS NULL",
        "ALTER TABLE companies ADD COLUMN IF NOT EXISTS expected_earnings_date TIMESTAMPTZ",
        "ALTER TABLE companies ADD COLUMN IF NOT EXISTS current_health_score DOUBLE PRECISION",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS first_name VARCHAR(100)",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS last_name VARCHAR(100)",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS date_of_birth DATE",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS email_verified BOOLEAN DEFAULT FALSE",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS email_verification_token VARCHAR(128)",
        "UPDATE users SET email_verified = TRUE WHERE first_name IS NULL",
    ]
    async with engine.begin() as conn:
        for stmt in statements:
            await conn.execute(text(stmt))


async def create_tables() -> list[str]:
    """Create every table defined in models.py and return table names."""
    # Import engine after env validation; register all models on Base.metadata
    from backend.app.database import engine
    from backend.app.models import (  # noqa: F401
        Alert,
        Base,
        Chunk,
        Company,
        Credit,
        DeviceToken,
        Filing,
        HealthScore,
        Holding,
        Portfolio,
        Referral,
        InsiderTransaction,
        Subscription,
        Transcript,
        User,
    )

    table_names = sorted(Base.metadata.tables.keys())

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # Confirm tables exist in the database
        existing = await conn.run_sync(
            lambda sync_conn: inspect(sync_conn).get_table_names()
        )

    created = [name for name in table_names if name in existing]
    return created


async def run_init() -> None:
    database_url = validate_database_url()
    # Mask password in log output
    safe_url = database_url.split("@")[-1] if "@" in database_url else database_url
    print(f"Connecting via public proxy: ...@{safe_url}")
    print()

    try:
        from backend.app.database import engine

        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        print("✓ Database connection successful\n")
    except Exception as exc:
        print(f"✗ Database connection failed: {exc}")
        await engine.dispose()
        sys.exit(1)

    print("Creating tables...")
    created = await create_tables()
    await ensure_schema_updates()
    print("✓ Schema updates applied")

    print()
    print("✓ Database initialization complete\n")
    for name in created:
        print(f"  ✓ {name}")
    print(f"\n{len(created)} table(s) ready.")

    from backend.app.database import engine

    await engine.dispose()


def main() -> None:
    """Entry point: python -m backend.app.init_db"""
    asyncio.run(run_init())


if __name__ == "__main__":
    main()
