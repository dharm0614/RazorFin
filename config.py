"""Load RazorFin settings from `.env` and the process environment."""

from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_PROJECT_ROOT = Path(__file__).resolve().parent
load_dotenv(_PROJECT_ROOT / ".env", override=False)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Railway
    database_url: str = Field(alias="DATABASE_URL")

    # Upstash
    redis_url: str = Field(alias="REDIS_URL")
    upstash_redis_rest_url: str = Field(alias="UPSTASH_REDIS_REST_URL")
    upstash_redis_rest_token: str = Field(alias="UPSTASH_REDIS_REST_TOKEN")

    # Anthropic
    anthropic_api_key: str = Field(alias="ANTHROPIC_API_KEY")

    # Pinecone
    pinecone_api_key: str = Field(alias="PINECONE_API_KEY")
    pinecone_host: str = Field(alias="PINECONE_HOST")
    pinecone_index: str = Field(alias="PINECONE_INDEX")

    # LlamaParse
    llamaparse_api_key: str = Field(alias="LLAMAPARSE_API_KEY")

    # Voyage AI
    voyage_api_key: str = Field(alias="VOYAGE_API_KEY")
    voyage_model: str = Field(default="voyage-finance-2", alias="VOYAGE_MODEL")

    # Financial Modeling Prep
    fmp_api_key: str | None = Field(default=None, alias="FMP_API_KEY")

    # Stripe
    stripe_secret_key: str = Field(alias="STRIPE_SECRET_KEY")
    stripe_publishable_key: str = Field(alias="STRIPE_PUBLISHABLE_KEY")
    stripe_gold_product_id: str | None = Field(default=None, alias="STRIPE_GOLD_PRODUCT_ID")
    stripe_platinum_product_id: str | None = Field(
        default=None, alias="STRIPE_PLATINUM_PRODUCT_ID"
    )
    stripe_gold_price_id: str = Field(alias="STRIPE_GOLD_PRICE_ID")
    stripe_platinum_price_id: str = Field(alias="STRIPE_PLATINUM_PRICE_ID")
    stripe_webhook_secret: str = Field(alias="STRIPE_WEBHOOK_SECRET")

    # Plaid (optional until configured)
    plaid_client_id: str | None = Field(default=None, alias="PLAID_CLIENT_ID")
    plaid_secret_sandbox: str | None = Field(default=None, alias="PLAID_SECRET_SANDBOX")
    plaid_env: str | None = Field(default="sandbox", alias="PLAID_ENV")
    plaid_sandbox_username: str | None = Field(
        default="user_good", alias="PLAID_SANDBOX_USERNAME"
    )
    plaid_sandbox_password: str | None = Field(
        default="pass_good", alias="PLAID_SANDBOX_PASSWORD"
    )
    plaid_secret_production: str | None = Field(
        default=None, alias="PLAID_SECRET_PRODUCTION"
    )

    # Auth
    jwt_secret: str = Field(alias="JWT_SECRET")
    internal_api_key: str | None = Field(default=None, alias="INTERNAL_API_KEY")
    app_public_url: str | None = Field(default=None, alias="APP_PUBLIC_URL")

    # Email (optional — verification links are logged if SMTP is not configured)
    smtp_host: str | None = Field(default=None, alias="SMTP_HOST")
    smtp_port: int = Field(default=587, alias="SMTP_PORT")
    smtp_user: str | None = Field(default=None, alias="SMTP_USER")
    smtp_password: str | None = Field(default=None, alias="SMTP_PASSWORD")
    smtp_from: str | None = Field(default=None, alias="SMTP_FROM")

    @property
    def plaid_secret(self) -> str | None:
        """Sandbox or production Plaid secret based on PLAID_ENV."""
        env = (self.plaid_env or "sandbox").lower()
        if env == "production":
            return self.plaid_secret_production
        return self.plaid_secret_sandbox


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
