"""Hourly worker: generate earnings aftermath analyses for new transcripts."""

from __future__ import annotations

import asyncio
import logging
import time

from backend.app.earnings_aftermath_service import run_aftermath_batch

logger = logging.getLogger(__name__)
INTERVAL_SECONDS = 3600


async def _loop() -> None:
    while True:
        try:
            count = await run_aftermath_batch()
            logger.info("Earnings aftermath worker processed %s transcript(s)", count)
        except Exception:
            logger.exception("Earnings aftermath worker failed")
        await asyncio.sleep(INTERVAL_SECONDS)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    asyncio.run(_loop())


if __name__ == "__main__":
    main()
