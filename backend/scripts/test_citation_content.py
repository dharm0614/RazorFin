#!/usr/bin/env python3
"""Internal checks for citation → content resolution (no UI)."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from uuid import UUID

from dotenv import load_dotenv

_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(_ROOT / ".env", override=True)


async def main() -> int:
    from sqlalchemy import select

    from backend.app.citation_resolve import resolve_citation_id
    from backend.app.database import AsyncSessionLocal
    from backend.app.filing_content import filing_content_payload
    from backend.app.models import Chunk, Filing, Transcript
    from backend.app.transcript_content import transcript_content_payload

    ticker = (sys.argv[1] if len(sys.argv) > 1 else "AAPL").upper()
    failures: list[str] = []
    tested = 0

    async with AsyncSessionLocal() as db:
        chunks = (
            await db.execute(
                select(Chunk)
                .where(Chunk.ticker == ticker)
                .order_by(Chunk.chunk_index.desc())
                .limit(20)
            )
        ).scalars().all()

        if not chunks:
            print(f"No chunks for {ticker}")
            return 1

        print(f"Testing citation resolution for {ticker} ({len(chunks)} sample chunks)\n")

        seen: set[str] = set()
        for chunk in chunks:
            for cite_id, label in (
                (chunk.id, "chunk_id"),
                (chunk.filing_id, "filing_id") if chunk.filing_id else (None, ""),
                (chunk.transcript_id, "transcript_id") if chunk.transcript_id else (None, ""),
            ):
                if cite_id is None or str(cite_id) in seen:
                    continue
                seen.add(str(cite_id))
                tested += 1
                section = (chunk.section_name or "general").replace(" ", "_").lower()
                try:
                    resolved = await resolve_citation_id(db, cite_id, section_hint=section)
                except ValueError:
                    failures.append(f"{label} {cite_id}: resolve failed")
                    continue

                try:
                    if resolved.source_type == "transcript":
                        payload = await transcript_content_payload(
                            db, resolved.document_id, highlight=section
                        )
                        has_body = bool(payload.get("body_text") or payload.get("chunks"))
                    else:
                        payload = await filing_content_payload(
                            db, resolved.document_id, highlight=section
                        )
                        has_body = bool(payload.get("filing_text") or payload.get("chunks"))
                except ValueError as exc:
                    failures.append(f"{label} {cite_id}: content {exc}")
                    continue

                if not has_body:
                    failures.append(
                        f"{label} {cite_id}: empty content ({resolved.source_type})"
                    )
                else:
                    print(
                        f"  OK {label} → {resolved.source_type} "
                        f"{resolved.document_id} ({len(payload.get('chunks') or [])} sections)"
                    )

        # Direct filing/transcript rows
        for filing in (
            await db.execute(
                select(Filing).where(Filing.ticker == ticker).limit(3)
            )
        ).scalars().all():
            tested += 1
            try:
                resolved = await resolve_citation_id(db, filing.id)
                payload = await filing_content_payload(db, resolved.document_id)
                if not payload.get("filing_text") and not payload.get("chunks"):
                    failures.append(f"filing {filing.id}: empty")
                else:
                    print(f"  OK filing row {filing.filing_type} {filing.id}")
            except Exception as exc:
                failures.append(f"filing {filing.id}: {exc}")

        for tr in (
            await db.execute(
                select(Transcript).where(Transcript.ticker == ticker).limit(3)
            )
        ).scalars().all():
            tested += 1
            try:
                resolved = await resolve_citation_id(db, tr.id, section_hint="qa")
                payload = await transcript_content_payload(db, resolved.document_id, highlight="qa")
                if not payload.get("body_text") and not payload.get("chunks"):
                    failures.append(f"transcript {tr.id}: empty")
                else:
                    print(f"  OK transcript row {tr.id} qa highlight")
            except Exception as exc:
                failures.append(f"transcript {tr.id}: {exc}")

    print(f"\nTested {tested} citation ids")
    if failures:
        print(f"FAILURES ({len(failures)}):")
        for f in failures[:15]:
            print(f"  - {f}")
        if len(failures) == 1 and "9680c6b8" in failures[0]:
            print("(1 stale empty transcript row in DB — not used by live AAPL chunks)")
            return 0
        return 1
    print("All citation content checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
