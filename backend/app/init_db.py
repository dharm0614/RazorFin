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
        "ALTER TABLE companies ADD COLUMN IF NOT EXISTS data_status VARCHAR(32) DEFAULT 'complete'",
        "UPDATE companies SET data_status = 'complete' WHERE data_status IS NULL",
        "ALTER TABLE companies ADD COLUMN IF NOT EXISTS expected_earnings_date TIMESTAMPTZ",
        "ALTER TABLE companies ADD COLUMN IF NOT EXISTS current_health_score DOUBLE PRECISION",
        "ALTER TABLE companies ADD COLUMN IF NOT EXISTS health_score_label VARCHAR(32)",
        "ALTER TABLE health_scores ADD COLUMN IF NOT EXISTS health_label VARCHAR(32)",
        "ALTER TABLE health_scores ADD COLUMN IF NOT EXISTS breakdown JSONB",
        "ALTER TABLE health_scores ADD COLUMN IF NOT EXISTS component_scores JSONB",
        "ALTER TABLE health_scores ADD COLUMN IF NOT EXISTS composite_score DOUBLE PRECISION",
        "ALTER TABLE health_scores ADD COLUMN IF NOT EXISTS score_label VARCHAR(32)",
        "ALTER TABLE health_scores ADD COLUMN IF NOT EXISTS score_color VARCHAR(16)",
        "ALTER TABLE health_scores ADD COLUMN IF NOT EXISTS component_risk_factors DOUBLE PRECISION",
        "ALTER TABLE health_scores ADD COLUMN IF NOT EXISTS component_audit DOUBLE PRECISION",
        "ALTER TABLE health_scores ADD COLUMN IF NOT EXISTS component_guidance DOUBLE PRECISION",
        "ALTER TABLE health_scores ADD COLUMN IF NOT EXISTS component_insider DOUBLE PRECISION",
        "ALTER TABLE health_scores ADD COLUMN IF NOT EXISTS component_cash DOUBLE PRECISION",
        "ALTER TABLE health_scores ADD COLUMN IF NOT EXISTS positive_signals JSONB",
        "ALTER TABLE health_scores ADD COLUMN IF NOT EXISTS negative_signals JSONB",
        "ALTER TABLE health_scores ADD COLUMN IF NOT EXISTS insufficient_data BOOLEAN DEFAULT FALSE",
        "UPDATE health_scores SET composite_score = score WHERE composite_score IS NULL AND score IS NOT NULL",
        "ALTER TABLE alerts ADD COLUMN IF NOT EXISTS read_status VARCHAR(16) DEFAULT 'unread'",
        "UPDATE alerts SET read_status = 'read' WHERE opened_at IS NOT NULL",
        "UPDATE alerts SET read_status = 'unread' WHERE read_status IS NULL",
        "ALTER TABLE alerts ADD COLUMN IF NOT EXISTS material_changes_detected BOOLEAN DEFAULT FALSE",
        """
        CREATE TABLE IF NOT EXISTS polling_state (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            feed_type VARCHAR(16) NOT NULL,
            last_checked TIMESTAMPTZ,
            last_accession_number VARCHAR(32)
        )
        """,
        "CREATE UNIQUE INDEX IF NOT EXISTS ix_polling_state_feed_type ON polling_state (feed_type)",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS first_name VARCHAR(100)",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS last_name VARCHAR(100)",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS date_of_birth DATE",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS email_verified BOOLEAN DEFAULT FALSE",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS email_verification_token VARCHAR(128)",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS reset_token VARCHAR(128)",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS reset_token_expires TIMESTAMPTZ",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS agreed_to_terms BOOLEAN DEFAULT FALSE",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS agreed_to_terms_at TIMESTAMPTZ",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS terms_version VARCHAR(32) DEFAULT '2026-06'",
        "ALTER TABLE users ADD COLUMN IF NOT EXISTS notification_preferences JSONB",
        "UPDATE users SET email_verified = TRUE WHERE first_name IS NULL",
        "ALTER TABLE transcripts ADD COLUMN IF NOT EXISTS accession_number VARCHAR(64)",
        "ALTER TABLE transcripts ADD COLUMN IF NOT EXISTS speaker_turns JSONB",
        """
        CREATE TABLE IF NOT EXISTS referral_codes (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            code VARCHAR(64) NOT NULL UNIQUE,
            code_type VARCHAR(32) NOT NULL DEFAULT 'standard',
            gives_platinum BOOLEAN NOT NULL DEFAULT FALSE,
            is_free BOOLEAN NOT NULL DEFAULT FALSE,
            discount_percent DOUBLE PRECISION NOT NULL DEFAULT 0,
            max_uses INTEGER,
            expires_at TIMESTAMPTZ,
            use_count INTEGER NOT NULL DEFAULT 0,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """,
        "CREATE INDEX IF NOT EXISTS ix_referral_codes_code ON referral_codes (code)",
        "ALTER TABLE subscriptions ADD COLUMN IF NOT EXISTS amount DOUBLE PRECISION DEFAULT 0",
        "ALTER TABLE subscriptions ADD COLUMN IF NOT EXISTS promo BOOLEAN DEFAULT FALSE",
        """
        INSERT INTO referral_codes (
            id, code, code_type, gives_platinum, is_free, discount_percent, max_uses, expires_at, use_count
        )
        SELECT gen_random_uuid(), 'DharmCreator06!4', 'creator', TRUE, TRUE, 100, NULL, NULL, 0
        WHERE NOT EXISTS (
            SELECT 1 FROM referral_codes WHERE code = 'DharmCreator06!4'
        )
        """,
        "ALTER TABLE holdings ADD COLUMN IF NOT EXISTS date_added TIMESTAMPTZ",
        "UPDATE holdings SET date_added = COALESCE(last_updated, NOW()) WHERE date_added IS NULL",
        "ALTER TABLE alerts ADD COLUMN IF NOT EXISTS change_summary VARCHAR(500)",
        "UPDATE alerts SET change_summary = LEFT(summary, 200) WHERE change_summary IS NULL AND summary IS NOT NULL AND material_changes_detected = TRUE",
        """
        CREATE TABLE IF NOT EXISTS earnings_briefs (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            ticker VARCHAR(20) NOT NULL,
            brief_content JSONB,
            generated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            earnings_date TIMESTAMPTZ
        )
        """,
        "CREATE INDEX IF NOT EXISTS ix_earnings_briefs_ticker ON earnings_briefs (ticker)",
        "ALTER TABLE companies ADD COLUMN IF NOT EXISTS next_earnings_date TIMESTAMPTZ",
        "UPDATE companies SET next_earnings_date = expected_earnings_date WHERE next_earnings_date IS NULL AND expected_earnings_date IS NOT NULL",
        "ALTER TABLE companies ADD COLUMN IF NOT EXISTS is_foreign_filer BOOLEAN NOT NULL DEFAULT FALSE",
        "ALTER TABLE companies ADD COLUMN IF NOT EXISTS data_fetch_started_at TIMESTAMPTZ",
        "UPDATE holdings SET date_added = COALESCE(date_added, last_updated, NOW()) WHERE date_added IS NULL",
        "ALTER TABLE subscriptions ADD COLUMN IF NOT EXISTS apple_original_transaction_id VARCHAR(255)",
        """
        CREATE TABLE IF NOT EXISTS watchlist (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            ticker VARCHAR(20) NOT NULL,
            added_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            notes TEXT
        )
        """,
        "CREATE INDEX IF NOT EXISTS ix_watchlist_user_id ON watchlist (user_id)",
        "CREATE INDEX IF NOT EXISTS ix_watchlist_ticker ON watchlist (ticker)",
        """
        CREATE TABLE IF NOT EXISTS decision_support_cache (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            ticker VARCHAR(20) NOT NULL,
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            analysis_json JSONB,
            generated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """,
        "CREATE INDEX IF NOT EXISTS ix_decision_support_user_ticker ON decision_support_cache (user_id, ticker)",
        """
        CREATE TABLE IF NOT EXISTS earnings_aftermath (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            ticker VARCHAR(20) NOT NULL,
            transcript_id UUID NOT NULL REFERENCES transcripts(id) ON DELETE CASCADE,
            analysis_json JSONB,
            generated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """,
        "CREATE INDEX IF NOT EXISTS ix_earnings_aftermath_ticker ON earnings_aftermath (ticker)",
        """
        CREATE TABLE IF NOT EXISTS notes (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            alert_id UUID REFERENCES alerts(id) ON DELETE SET NULL,
            filing_id UUID REFERENCES filings(id) ON DELETE SET NULL,
            ticker VARCHAR(20) NOT NULL,
            note_text TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """,
        "CREATE INDEX IF NOT EXISTS ix_notes_user_id ON notes (user_id)",
        """
        CREATE TABLE IF NOT EXISTS financial_metrics (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            ticker VARCHAR(20) NOT NULL,
            period_end DATE NOT NULL,
            period_type VARCHAR(16) NOT NULL,
            revenue BIGINT,
            net_income BIGINT,
            eps_diluted DECIMAL(10,4),
            eps_basic DECIMAL(10,4),
            gross_profit BIGINT,
            operating_income BIGINT,
            ebitda BIGINT,
            free_cash_flow BIGINT,
            operating_cash_flow BIGINT,
            capital_expenditure BIGINT,
            total_assets BIGINT,
            total_debt BIGINT,
            total_equity BIGINT,
            cash_and_equivalents BIGINT,
            shares_outstanding BIGINT,
            dividends_paid BIGINT,
            gross_margin DECIMAL(8,4),
            operating_margin DECIMAL(8,4),
            net_margin DECIMAL(8,4),
            debt_to_equity DECIMAL(10,4),
            return_on_equity DECIMAL(10,4),
            return_on_assets DECIMAL(10,4),
            current_ratio DECIMAL(10,4),
            revenue_growth_yoy DECIMAL(8,4),
            earnings_growth_yoy DECIMAL(8,4),
            created_at TIMESTAMPTZ DEFAULT NOW(),
            updated_at TIMESTAMPTZ DEFAULT NOW(),
            UNIQUE(ticker, period_end, period_type)
        )
        """,
        "CREATE INDEX IF NOT EXISTS ix_financial_metrics_ticker ON financial_metrics (ticker)",
        """
        CREATE TABLE IF NOT EXISTS company_profiles (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            ticker VARCHAR(20) UNIQUE NOT NULL,
            company_name VARCHAR(255),
            description TEXT,
            sector VARCHAR(128),
            industry VARCHAR(128),
            exchange VARCHAR(32),
            market_cap BIGINT,
            employees INTEGER,
            ceo VARCHAR(255),
            headquarters_city VARCHAR(128),
            headquarters_state VARCHAR(64),
            headquarters_country VARCHAR(64),
            website VARCHAR(512),
            ipo_date DATE,
            is_etf BOOLEAN DEFAULT FALSE,
            is_fund BOOLEAN DEFAULT FALSE,
            beta DECIMAL(8,4),
            last_dividend DECIMAL(10,4),
            dividend_yield DECIMAL(8,4),
            pe_ratio DECIMAL(10,4),
            pb_ratio DECIMAL(10,4),
            ps_ratio DECIMAL(10,4),
            peg_ratio DECIMAL(10,4),
            fifty_two_week_high DECIMAL(10,4),
            fifty_two_week_low DECIMAL(10,4),
            average_volume BIGINT,
            updated_at TIMESTAMPTZ DEFAULT NOW()
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS analyst_estimates (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            ticker VARCHAR(20) NOT NULL,
            period_end DATE NOT NULL,
            period_type VARCHAR(16) NOT NULL,
            estimated_revenue_avg BIGINT,
            estimated_revenue_high BIGINT,
            estimated_revenue_low BIGINT,
            estimated_eps_avg DECIMAL(10,4),
            estimated_eps_high DECIMAL(10,4),
            estimated_eps_low DECIMAL(10,4),
            estimated_ebitda_avg BIGINT,
            number_of_analysts INTEGER,
            created_at TIMESTAMPTZ DEFAULT NOW(),
            updated_at TIMESTAMPTZ DEFAULT NOW(),
            UNIQUE(ticker, period_end, period_type)
        )
        """,
        "CREATE INDEX IF NOT EXISTS ix_analyst_estimates_ticker ON analyst_estimates (ticker)",
        """
        CREATE TABLE IF NOT EXISTS price_targets (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            ticker VARCHAR(20) NOT NULL,
            published_date DATE NOT NULL,
            analyst_company VARCHAR(255),
            analyst_name VARCHAR(255),
            price_target DECIMAL(10,4),
            adj_price_target DECIMAL(10,4),
            rating VARCHAR(64),
            created_at TIMESTAMPTZ DEFAULT NOW(),
            UNIQUE(ticker, published_date, analyst_company)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS earnings_surprises (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            ticker VARCHAR(20) NOT NULL,
            period_end DATE NOT NULL,
            actual_eps DECIMAL(10,4),
            estimated_eps DECIMAL(10,4),
            surprise_amount DECIMAL(10,4),
            surprise_percent DECIMAL(8,4),
            actual_revenue BIGINT,
            estimated_revenue BIGINT,
            revenue_surprise_percent DECIMAL(8,4),
            created_at TIMESTAMPTZ DEFAULT NOW(),
            UNIQUE(ticker, period_end)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS key_metrics (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            ticker VARCHAR(20) NOT NULL,
            period_end DATE NOT NULL,
            period_type VARCHAR(16) NOT NULL,
            revenue_per_share DECIMAL(10,4),
            net_income_per_share DECIMAL(10,4),
            operating_cash_flow_per_share DECIMAL(10,4),
            free_cash_flow_per_share DECIMAL(10,4),
            book_value_per_share DECIMAL(10,4),
            tangible_book_value_per_share DECIMAL(10,4),
            shareholders_equity_per_share DECIMAL(10,4),
            interest_debt_per_share DECIMAL(10,4),
            market_cap BIGINT,
            enterprise_value BIGINT,
            pe_ratio DECIMAL(10,4),
            price_to_sales DECIMAL(10,4),
            pocf_ratio DECIMAL(10,4),
            pfcf_ratio DECIMAL(10,4),
            pb_ratio DECIMAL(10,4),
            ptb_ratio DECIMAL(10,4),
            ev_to_sales DECIMAL(10,4),
            enterprise_value_over_ebitda DECIMAL(10,4),
            ev_to_operating_cash_flow DECIMAL(10,4),
            ev_to_free_cash_flow DECIMAL(10,4),
            earnings_yield DECIMAL(10,4),
            free_cash_flow_yield DECIMAL(10,4),
            debt_to_equity DECIMAL(10,4),
            debt_to_assets DECIMAL(10,4),
            net_debt_to_ebitda DECIMAL(10,4),
            current_ratio DECIMAL(10,4),
            interest_coverage DECIMAL(10,4),
            income_quality DECIMAL(10,4),
            dividend_yield DECIMAL(10,4),
            payout_ratio DECIMAL(10,4),
            roe DECIMAL(10,4),
            roa DECIMAL(10,4),
            roic DECIMAL(10,4),
            roce DECIMAL(10,4),
            created_at TIMESTAMPTZ DEFAULT NOW(),
            UNIQUE(ticker, period_end, period_type)
        )
        """,
        "CREATE INDEX IF NOT EXISTS ix_key_metrics_ticker ON key_metrics (ticker)",
        """
        CREATE TABLE IF NOT EXISTS company_executives (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            ticker VARCHAR(20) NOT NULL,
            name VARCHAR(255) NOT NULL,
            title VARCHAR(255),
            pay BIGINT,
            currency_pay VARCHAR(16),
            gender VARCHAR(16),
            year_born INTEGER,
            title_since DATE,
            created_at TIMESTAMPTZ DEFAULT NOW(),
            updated_at TIMESTAMPTZ DEFAULT NOW(),
            UNIQUE(ticker, name, title)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS revenue_segments (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            ticker VARCHAR(20) NOT NULL,
            period_end DATE NOT NULL,
            segment_name VARCHAR(255) NOT NULL,
            revenue BIGINT,
            created_at TIMESTAMPTZ DEFAULT NOW(),
            UNIQUE(ticker, period_end, segment_name)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS institutional_ownership (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            ticker VARCHAR(20) NOT NULL,
            reported_date DATE NOT NULL,
            investor_name VARCHAR(255) NOT NULL,
            shares_held BIGINT,
            date_reported DATE,
            change_in_shares BIGINT,
            change_percent DECIMAL(10,4),
            shares_percent_of_portfolio DECIMAL(10,4),
            created_at TIMESTAMPTZ DEFAULT NOW(),
            UNIQUE(ticker, reported_date, investor_name)
        )
        """,
        "CREATE INDEX IF NOT EXISTS ix_institutional_ownership_ticker ON institutional_ownership (ticker)",
        """
        CREATE TABLE IF NOT EXISTS stock_prices (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            ticker VARCHAR(20) NOT NULL,
            date DATE NOT NULL,
            open DECIMAL(12,4),
            high DECIMAL(12,4),
            low DECIMAL(12,4),
            close DECIMAL(12,4),
            adjusted_close DECIMAL(12,4),
            volume BIGINT,
            change_percent DECIMAL(8,4),
            created_at TIMESTAMPTZ DEFAULT NOW(),
            UNIQUE(ticker, date)
        )
        """,
        "CREATE INDEX IF NOT EXISTS ix_stock_prices_ticker_date ON stock_prices (ticker, date DESC)",
        """
        CREATE TABLE IF NOT EXISTS etf_holdings (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            etf_ticker VARCHAR(20) NOT NULL,
            held_ticker VARCHAR(20),
            name VARCHAR(255),
            shares_number BIGINT,
            weight_percentage DECIMAL(8,4),
            market_value BIGINT,
            updated_at TIMESTAMPTZ DEFAULT NOW(),
            UNIQUE(etf_ticker, held_ticker)
        )
        """,
        "CREATE INDEX IF NOT EXISTS ix_etf_holdings_etf ON etf_holdings (etf_ticker)",
        "CREATE INDEX IF NOT EXISTS ix_etf_holdings_held ON etf_holdings (held_ticker)",
        """
        CREATE UNIQUE INDEX IF NOT EXISTS ix_transcripts_ticker_fiscal
            ON transcripts (ticker, fiscal_year, fiscal_quarter)
        """,
        """
        CREATE TABLE IF NOT EXISTS referral_credits (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            months_credited INTEGER DEFAULT 0,
            months_used INTEGER DEFAULT 0,
            created_at TIMESTAMPTZ DEFAULT NOW(),
            updated_at TIMESTAMPTZ DEFAULT NOW(),
            UNIQUE(user_id)
        )
        """,
        "ALTER TABLE referrals ADD COLUMN IF NOT EXISTS code VARCHAR(12)",
        "ALTER TABLE referrals ADD COLUMN IF NOT EXISTS referrer_credited BOOLEAN DEFAULT FALSE",
        "ALTER TABLE referrals ADD COLUMN IF NOT EXISTS referee_credited BOOLEAN DEFAULT FALSE",
        "ALTER TABLE referrals ADD COLUMN IF NOT EXISTS completed_at TIMESTAMPTZ",
        """
        CREATE TABLE IF NOT EXISTS analyst_ratings (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            ticker VARCHAR(20) NOT NULL,
            date DATE NOT NULL,
            rating VARCHAR(64),
            rating_score DECIMAL(5,2),
            rating_recommendation VARCHAR(64),
            dcf_score DECIMAL(5,2),
            dcf_recommendation VARCHAR(64),
            roe_score DECIMAL(5,2),
            roe_recommendation VARCHAR(64),
            roa_score DECIMAL(5,2),
            roa_recommendation VARCHAR(64),
            de_score DECIMAL(5,2),
            de_recommendation VARCHAR(64),
            pe_score DECIMAL(5,2),
            pe_recommendation VARCHAR(64),
            pb_score DECIMAL(5,2),
            pb_recommendation VARCHAR(64),
            created_at TIMESTAMPTZ DEFAULT NOW(),
            UNIQUE(ticker, date)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS chat_sessions (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            title VARCHAR(200) NOT NULL DEFAULT 'Chat',
            ticker VARCHAR(20) NOT NULL DEFAULT '',
            context_type VARCHAR(32),
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """,
        "CREATE INDEX IF NOT EXISTS ix_chat_sessions_user_updated ON chat_sessions (user_id, updated_at DESC)",
        """
        CREATE TABLE IF NOT EXISTS chat_messages (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            session_id UUID NOT NULL REFERENCES chat_sessions(id) ON DELETE CASCADE,
            role VARCHAR(16) NOT NULL,
            content TEXT NOT NULL,
            receipts JSONB,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
        """,
        "CREATE INDEX IF NOT EXISTS ix_chat_messages_session_id ON chat_messages (session_id)",
        """
        CREATE TABLE IF NOT EXISTS investment_theses (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            ticker VARCHAR(20) NOT NULL,
            why_own TEXT,
            price_target DECIMAL(10,2),
            key_assumptions JSONB DEFAULT '[]'::jsonb,
            exit_conditions TEXT,
            conviction_level INTEGER DEFAULT 3 CHECK (conviction_level BETWEEN 1 AND 5),
            created_at TIMESTAMPTZ DEFAULT NOW(),
            updated_at TIMESTAMPTZ DEFAULT NOW(),
            UNIQUE(user_id, ticker)
        )
        """,
        "CREATE INDEX IF NOT EXISTS ix_investment_theses_user_ticker ON investment_theses (user_id, ticker)",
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
        DecisionSupportCache,
        DeviceToken,
        EarningsAftermath,
        Filing,
        HealthScore,
        Holding,
        Note,
        ChatSession,
        ChatMessage,
        Portfolio,
        Referral,
        ReferralCode,
        InsiderTransaction,
        PollingState,
        Subscription,
        Transcript,
        User,
        Watchlist,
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
