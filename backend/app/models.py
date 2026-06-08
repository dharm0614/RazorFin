"""SQLAlchemy 2.0 async ORM models for RazorFin."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

if TYPE_CHECKING:
    pass


class Base(DeclarativeBase):
    """Declarative base for all RazorFin models."""


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    first_name: Mapped[Optional[str]] = mapped_column(String(100))
    last_name: Mapped[Optional[str]] = mapped_column(String(100))
    date_of_birth: Mapped[Optional[date]] = mapped_column(Date)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    email_verification_token: Mapped[Optional[str]] = mapped_column(String(128))
    reset_token: Mapped[Optional[str]] = mapped_column(String(128))
    reset_token_expires: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    password_hash: Mapped[Optional[str]] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    subscription_status: Mapped[str] = mapped_column(
        String(50), default="free", nullable=False
    )
    stripe_customer_id: Mapped[Optional[str]] = mapped_column(String(255))
    referral_code: Mapped[Optional[str]] = mapped_column(String(64), unique=True)
    referred_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    agreed_to_terms: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    agreed_to_terms_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    terms_version: Mapped[Optional[str]] = mapped_column(String(32), default="2026-06")
    notification_preferences: Mapped[Optional[dict]] = mapped_column(JSONB)

    referrer: Mapped[Optional["User"]] = relationship(
        "User",
        remote_side=[id],
        foreign_keys=[referred_by],
        back_populates="referrals_received",
    )
    referrals_received: Mapped[list["User"]] = relationship(
        "User",
        foreign_keys=[referred_by],
        back_populates="referrer",
    )
    subscriptions: Mapped[list["Subscription"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    portfolio: Mapped[Optional["Portfolio"]] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    alerts: Mapped[list["Alert"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    credits: Mapped[Optional["Credit"]] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    device_tokens: Mapped[list["DeviceToken"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    watchlist_items: Mapped[list["Watchlist"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    notes: Mapped[list["Note"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    investment_theses: Mapped[list["InvestmentThesis"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    chat_sessions: Mapped[list["ChatSession"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    referrals_made: Mapped[list["Referral"]] = relationship(
        "Referral",
        foreign_keys="Referral.referrer_id",
        back_populates="referrer",
        cascade="all, delete-orphan",
    )
    referrals_as_referred: Mapped[list["Referral"]] = relationship(
        "Referral",
        foreign_keys="Referral.referred_id",
        back_populates="referred",
        cascade="all, delete-orphan",
    )


class Subscription(Base):
    __tablename__ = "subscriptions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    stripe_subscription_id: Mapped[Optional[str]] = mapped_column(
        String(255), unique=True
    )
    plan_type: Mapped[Optional[str]] = mapped_column(String(50))
    status: Mapped[Optional[str]] = mapped_column(String(50))
    trial_end: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    current_period_end: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )
    discount_percentage: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    amount: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    promo: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    apple_original_transaction_id: Mapped[Optional[str]] = mapped_column(String(255))

    user: Mapped["User"] = relationship(back_populates="subscriptions")


class Portfolio(Base):
    __tablename__ = "portfolios"
    __table_args__ = (Index("ix_portfolios_user_id", "user_id"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    plaid_access_token: Mapped[Optional[str]] = mapped_column(Text)
    plaid_item_id: Mapped[Optional[str]] = mapped_column(String(255))
    last_synced: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    user: Mapped["User"] = relationship(back_populates="portfolio")
    holdings: Mapped[list["Holding"]] = relationship(
        back_populates="portfolio", cascade="all, delete-orphan"
    )


class Holding(Base):
    __tablename__ = "holdings"
    __table_args__ = (Index("ix_holdings_portfolio_id", "portfolio_id"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    portfolio_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("portfolios.id", ondelete="CASCADE"),
        nullable=False,
    )
    ticker: Mapped[str] = mapped_column(String(20), nullable=False)
    company_name: Mapped[Optional[str]] = mapped_column(String(255))
    quantity: Mapped[Optional[float]] = mapped_column(Float)
    market_value: Mapped[Optional[float]] = mapped_column(Float)
    last_updated: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    date_added: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    portfolio: Mapped["Portfolio"] = relationship(back_populates="holdings")


class Company(Base):
    __tablename__ = "companies"
    __table_args__ = (Index("ix_companies_ticker", "ticker"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    ticker: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    company_name: Mapped[Optional[str]] = mapped_column(String(255))
    exchange: Mapped[Optional[str]] = mapped_column(String(50))
    cik_number: Mapped[Optional[str]] = mapped_column(String(20))
    last_filing_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    expected_earnings_date: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )
    next_earnings_date: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )
    is_foreign_filer: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    data_fetch_started_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )
    build_status: Mapped[str] = mapped_column(String(50), default="ready", nullable=False)
    data_status: Mapped[str] = mapped_column(
        String(32), default="complete", nullable=False
    )
    current_health_score: Mapped[Optional[float]] = mapped_column(Float)
    health_score_label: Mapped[Optional[str]] = mapped_column(String(32))


class Transcript(Base):
    __tablename__ = "transcripts"
    __table_args__ = (
        Index("ix_transcripts_ticker", "ticker"),
        Index("ix_transcripts_earnings_date", "earnings_date"),
        Index("ix_transcripts_accession", "accession_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    ticker: Mapped[str] = mapped_column(String(20), nullable=False)
    company_name: Mapped[Optional[str]] = mapped_column(String(255))
    earnings_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    fiscal_quarter: Mapped[Optional[str]] = mapped_column(String(10))
    fiscal_year: Mapped[Optional[int]] = mapped_column(Integer)
    call_type: Mapped[str] = mapped_column(String(20), default="quarterly", nullable=False)
    raw_text: Mapped[Optional[str]] = mapped_column(Text)
    prepared_remarks: Mapped[Optional[str]] = mapped_column(Text)
    qa_section: Mapped[Optional[str]] = mapped_column(Text)
    accession_number: Mapped[Optional[str]] = mapped_column(String(64))
    speaker_turns: Mapped[Optional[list]] = mapped_column(JSONB)
    processing_status: Mapped[str] = mapped_column(
        String(50), default="pending", nullable=False
    )
    source: Mapped[str] = mapped_column(String(50), default="sec_edgar", nullable=False)
    source_url: Mapped[Optional[str]] = mapped_column(String(512), unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    chunks: Mapped[list["Chunk"]] = relationship(
        back_populates="transcript", cascade="all, delete-orphan"
    )


class InsiderTransaction(Base):
    __tablename__ = "insider_transactions"
    __table_args__ = (
        Index("ix_insider_transactions_ticker", "ticker"),
        Index("ix_insider_transactions_date", "transaction_date"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    ticker: Mapped[str] = mapped_column(String(20), nullable=False)
    filer_name: Mapped[Optional[str]] = mapped_column(String(255))
    filer_title: Mapped[Optional[str]] = mapped_column(String(255))
    transaction_type: Mapped[Optional[str]] = mapped_column(String(1))
    shares_amount: Mapped[Optional[float]] = mapped_column(Float)
    price_per_share: Mapped[Optional[float]] = mapped_column(Float)
    total_value: Mapped[Optional[float]] = mapped_column(Float)
    transaction_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    ownership_type: Mapped[Optional[str]] = mapped_column(String(50))
    post_transaction_shares: Mapped[Optional[float]] = mapped_column(Float)
    significance: Mapped[Optional[str]] = mapped_column(String(20))
    summary: Mapped[Optional[str]] = mapped_column(Text)
    form4_accession_number: Mapped[Optional[str]] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Filing(Base):
    __tablename__ = "filings"
    __table_args__ = (
        Index("ix_filings_ticker", "ticker"),
        Index("ix_filings_status", "processing_status"),
        Index("ix_filings_filed_at", "filed_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    ticker: Mapped[str] = mapped_column(String(20), nullable=False)
    filing_type: Mapped[Optional[str]] = mapped_column(String(20))
    fiscal_period: Mapped[Optional[str]] = mapped_column(String(50))
    filed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    accession_number: Mapped[Optional[str]] = mapped_column(String(64), unique=True)
    raw_text: Mapped[Optional[str]] = mapped_column(Text)
    processing_status: Mapped[str] = mapped_column(
        String(50), default="pending", nullable=False
    )

    chunks: Mapped[list["Chunk"]] = relationship(
        back_populates="filing", cascade="all, delete-orphan"
    )
    alerts: Mapped[list["Alert"]] = relationship(back_populates="filing")
    health_scores: Mapped[list["HealthScore"]] = relationship(
        back_populates="filing", cascade="all, delete-orphan"
    )


class Chunk(Base):
    __tablename__ = "chunks"
    __table_args__ = (
        Index("ix_chunks_ticker", "ticker"),
        Index("ix_chunks_filing_id", "filing_id"),
        Index("ix_chunks_transcript_id", "transcript_id"),
        Index("ix_chunks_source_type", "source_type"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    filing_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("filings.id", ondelete="CASCADE"),
        nullable=True,
    )
    transcript_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("transcripts.id", ondelete="CASCADE"),
        nullable=True,
    )
    source_type: Mapped[str] = mapped_column(String(32), default="filing", nullable=False)
    ticker: Mapped[str] = mapped_column(String(20), nullable=False)
    section_name: Mapped[Optional[str]] = mapped_column(String(255))
    speaker_name: Mapped[Optional[str]] = mapped_column(String(255))
    speaker_title: Mapped[Optional[str]] = mapped_column(String(255))
    page_number: Mapped[Optional[int]] = mapped_column(Integer)
    chunk_index: Mapped[Optional[int]] = mapped_column(Integer)
    raw_text: Mapped[Optional[str]] = mapped_column(Text)
    char_start: Mapped[Optional[int]] = mapped_column(Integer)
    char_end: Mapped[Optional[int]] = mapped_column(Integer)
    embedding_stored: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    filing: Mapped[Optional["Filing"]] = relationship(back_populates="chunks")
    transcript: Mapped[Optional["Transcript"]] = relationship(back_populates="chunks")


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (
        Index("ix_alerts_user_id", "user_id"),
        Index("ix_alerts_filing_id", "filing_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    ticker: Mapped[Optional[str]] = mapped_column(String(20))
    filing_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("filings.id", ondelete="SET NULL")
    )
    alert_type: Mapped[Optional[str]] = mapped_column(String(50))
    summary: Mapped[Optional[str]] = mapped_column(Text)
    old_text: Mapped[Optional[str]] = mapped_column(Text)
    new_text: Mapped[Optional[str]] = mapped_column(Text)
    chunk_ids: Mapped[Optional[dict]] = mapped_column(JSONB)
    delivered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    opened_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    read_status: Mapped[str] = mapped_column(String(16), default="unread", nullable=False)
    material_changes_detected: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    change_summary: Mapped[Optional[str]] = mapped_column(String(500))

    user: Mapped["User"] = relationship(back_populates="alerts")
    filing: Mapped[Optional["Filing"]] = relationship(back_populates="alerts")


class PollingState(Base):
    """Watermark for live EDGAR RSS pollers (one row per feed_type)."""

    __tablename__ = "polling_state"
    __table_args__ = (Index("ix_polling_state_feed_type", "feed_type", unique=True),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    feed_type: Mapped[str] = mapped_column(String(16), nullable=False)
    last_checked: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    last_accession_number: Mapped[Optional[str]] = mapped_column(String(32))


class ReferralCode(Base):
    """Promo / creator / standard referral codes (not user-to-user referral links)."""

    __tablename__ = "referral_codes"
    __table_args__ = (Index("ix_referral_codes_code", "code", unique=True),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    code_type: Mapped[str] = mapped_column(String(32), default="standard", nullable=False)
    gives_platinum: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_free: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    discount_percent: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    max_uses: Mapped[Optional[int]] = mapped_column(Integer)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    use_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Referral(Base):
    __tablename__ = "referrals"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    referrer_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    referred_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(50), default="pending", nullable=False)
    code: Mapped[Optional[str]] = mapped_column(String(12))
    referrer_credited: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    referee_credited: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    discount_applied: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    referrer: Mapped["User"] = relationship(
        foreign_keys=[referrer_id], back_populates="referrals_made"
    )
    referred: Mapped["User"] = relationship(
        foreign_keys=[referred_id], back_populates="referrals_as_referred"
    )


class Credit(Base):
    __tablename__ = "credits"
    __table_args__ = (Index("ix_credits_user_id", "user_id"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    credits_remaining: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    credits_used: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    billing_period: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    rollover_credits: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    user: Mapped["User"] = relationship(back_populates="credits")


class HealthScore(Base):
    __tablename__ = "health_scores"
    __table_args__ = (Index("ix_health_scores_ticker", "ticker"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    ticker: Mapped[str] = mapped_column(String(20), nullable=False)
    score: Mapped[Optional[float]] = mapped_column(Float)
    composite_score: Mapped[Optional[float]] = mapped_column(Float)
    previous_score: Mapped[Optional[float]] = mapped_column(Float)
    calculated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    filing_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("filings.id", ondelete="SET NULL")
    )
    health_label: Mapped[Optional[str]] = mapped_column(String(32))
    score_label: Mapped[Optional[str]] = mapped_column(String(32))
    score_color: Mapped[Optional[str]] = mapped_column(String(16))
    component_risk_factors: Mapped[Optional[float]] = mapped_column(Float)
    component_audit: Mapped[Optional[float]] = mapped_column(Float)
    component_guidance: Mapped[Optional[float]] = mapped_column(Float)
    component_insider: Mapped[Optional[float]] = mapped_column(Float)
    component_cash: Mapped[Optional[float]] = mapped_column(Float)
    positive_signals: Mapped[Optional[list]] = mapped_column(JSONB)
    negative_signals: Mapped[Optional[list]] = mapped_column(JSONB)
    insufficient_data: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    breakdown: Mapped[Optional[list]] = mapped_column(JSONB)
    component_scores: Mapped[Optional[dict]] = mapped_column(JSONB)

    filing: Mapped[Optional["Filing"]] = relationship(back_populates="health_scores")


class EarningsBrief(Base):
    __tablename__ = "earnings_briefs"
    __table_args__ = (Index("ix_earnings_briefs_ticker", "ticker"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    ticker: Mapped[str] = mapped_column(String(20), nullable=False)
    brief_content: Mapped[Optional[dict]] = mapped_column(JSONB)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    earnings_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))


class DeviceToken(Base):
    __tablename__ = "device_tokens"
    __table_args__ = (Index("ix_device_tokens_user_id", "user_id"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    expo_token: Mapped[Optional[str]] = mapped_column(Text)
    device_token: Mapped[Optional[str]] = mapped_column(Text)
    token: Mapped[Optional[str]] = mapped_column(Text)
    platform: Mapped[Optional[str]] = mapped_column(String(50))
    app_version: Mapped[Optional[str]] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    user: Mapped["User"] = relationship(back_populates="device_tokens")


class Watchlist(Base):
    __tablename__ = "watchlist"
    __table_args__ = (
        Index("ix_watchlist_user_id", "user_id"),
        Index("ix_watchlist_ticker", "ticker"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    ticker: Mapped[str] = mapped_column(String(20), nullable=False)
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    notes: Mapped[Optional[str]] = mapped_column(Text)

    user: Mapped["User"] = relationship(back_populates="watchlist_items")


class DecisionSupportCache(Base):
    __tablename__ = "decision_support_cache"
    __table_args__ = (Index("ix_decision_support_user_ticker", "user_id", "ticker"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    ticker: Mapped[str] = mapped_column(String(20), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    analysis_json: Mapped[Optional[dict]] = mapped_column(JSONB)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class EarningsAftermath(Base):
    __tablename__ = "earnings_aftermath"
    __table_args__ = (Index("ix_earnings_aftermath_ticker", "ticker"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    ticker: Mapped[str] = mapped_column(String(20), nullable=False)
    transcript_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("transcripts.id", ondelete="CASCADE"), nullable=False
    )
    analysis_json: Mapped[Optional[dict]] = mapped_column(JSONB)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Note(Base):
    __tablename__ = "notes"
    __table_args__ = (Index("ix_notes_user_id", "user_id"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    alert_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("alerts.id", ondelete="SET NULL")
    )
    filing_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("filings.id", ondelete="SET NULL")
    )
    ticker: Mapped[str] = mapped_column(String(20), nullable=False)
    note_text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    user: Mapped["User"] = relationship(back_populates="notes")


class InvestmentThesis(Base):
    __tablename__ = "investment_theses"
    __table_args__ = (
        UniqueConstraint("user_id", "ticker", name="uq_investment_theses_user_ticker"),
        Index("ix_investment_theses_user_ticker", "user_id", "ticker"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    ticker: Mapped[str] = mapped_column(String(20), nullable=False)
    why_own: Mapped[Optional[str]] = mapped_column(Text)
    price_target: Mapped[Optional[float]] = mapped_column(Numeric(10, 2))
    key_assumptions: Mapped[Optional[list]] = mapped_column(JSONB, default=list)
    exit_conditions: Mapped[Optional[str]] = mapped_column(Text)
    conviction_level: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    user: Mapped["User"] = relationship(back_populates="investment_theses")


class ChatSession(Base):
    __tablename__ = "chat_sessions"
    __table_args__ = (Index("ix_chat_sessions_user_updated", "user_id", "updated_at"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False, default="Chat")
    ticker: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    context_type: Mapped[Optional[str]] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    user: Mapped["User"] = relationship(back_populates="chat_sessions")
    messages: Mapped[list["ChatMessage"]] = relationship(
        back_populates="session", cascade="all, delete-orphan", order_by="ChatMessage.created_at"
    )


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (Index("ix_chat_messages_session_id", "session_id"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("chat_sessions.id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    receipts: Mapped[Optional[list]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    session: Mapped["ChatSession"] = relationship(back_populates="messages")
