"""RazorFin FastAPI application."""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from backend.app.api import (
    alert_routes,
    auth_routes,
    chat_routes,
    compare_routes,
    company_routes,
    credits_routes,
    debug_routes,
    filing_routes,
    insider_routes,
    plaid_routes,
    portfolio_routes,
    referral_routes,
    subscription_routes,
    user_routes,
    watchlist_routes,
    notes_routes,
    thesis_routes,
)
from backend.app.redis_client import close_redis

API_VERSION = "1.0.0"
LEGAL_DIR = Path(__file__).resolve().parent / "static" / "legal"


async def _run_startup() -> None:
    from backend.app.init_db import ensure_schema_updates

    await ensure_schema_updates()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await _run_startup()
    yield
    await close_redis()


app = FastAPI(
    title="RazorFin API",
    version=API_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_routes.router, prefix="/auth")
app.include_router(referral_routes.router)
app.include_router(subscription_routes.router, prefix="/subscriptions")
app.include_router(subscription_routes.webhook_router, prefix="/webhooks")
app.include_router(plaid_routes.router, prefix="/plaid")
app.include_router(credits_routes.router, prefix="/credits")
app.include_router(alert_routes.router, prefix="/alerts")
app.include_router(chat_routes.router, prefix="/chat")
app.include_router(compare_routes.router, prefix="/companies")
app.include_router(company_routes.router, prefix="/companies")
app.include_router(thesis_routes.router, prefix="/thesis")
app.include_router(filing_routes.router, prefix="/filings")
app.include_router(insider_routes.router, prefix="/insider")
app.include_router(portfolio_routes.router, prefix="/portfolio")
app.include_router(user_routes.router, prefix="/user")
app.include_router(watchlist_routes.router, prefix="/watchlist")
app.include_router(notes_routes.router, prefix="/notes")
app.include_router(debug_routes.router, prefix="/debug")


@app.get("/health")
async def health() -> dict[str, str]:
    return {
        "status": "ok",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "version": API_VERSION,
    }


@app.get("/terms", response_class=HTMLResponse)
async def terms_of_service() -> HTMLResponse:
    return HTMLResponse((LEGAL_DIR / "terms.html").read_text(encoding="utf-8"))


@app.get("/privacy", response_class=HTMLResponse)
async def privacy_policy() -> HTMLResponse:
    return HTMLResponse((LEGAL_DIR / "privacy.html").read_text(encoding="utf-8"))
