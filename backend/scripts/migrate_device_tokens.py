"""Add expo_token, device_token, app_version, updated_at to device_tokens."""

from __future__ import annotations

import asyncio

from sqlalchemy import text

from backend.app.database import engine


async def migrate() -> None:
    statements = [
        "ALTER TABLE device_tokens ADD COLUMN IF NOT EXISTS expo_token TEXT",
        "ALTER TABLE device_tokens ADD COLUMN IF NOT EXISTS device_token TEXT",
        "ALTER TABLE device_tokens ADD COLUMN IF NOT EXISTS app_version VARCHAR(50)",
        """
        ALTER TABLE device_tokens
        ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        """,
        """
        UPDATE device_tokens
        SET device_token = token
        WHERE device_token IS NULL AND token IS NOT NULL
        """,
    ]
    async with engine.begin() as conn:
        for stmt in statements:
            await conn.execute(text(stmt))
    print("device_tokens migration complete")


if __name__ == "__main__":
    asyncio.run(migrate())
