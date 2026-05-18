"""Production-ready Plaid API client (sandbox or production via PLAID_ENV)."""

from __future__ import annotations

from functools import lru_cache
from typing import Any
from uuid import UUID

from plaid.api import plaid_api
from plaid.api_client import ApiClient
from plaid.configuration import Configuration
from plaid.model.country_code import CountryCode
from plaid.model.investments_holdings_get_request import InvestmentsHoldingsGetRequest
from plaid.model.item_public_token_exchange_request import ItemPublicTokenExchangeRequest
from plaid.model.link_token_create_request import LinkTokenCreateRequest
from plaid.model.link_token_create_request_user import LinkTokenCreateRequestUser
from plaid.model.products import Products

from config import settings

PLAID_PRODUCTS = [Products("investments")]
PLAID_COUNTRY_CODES = [CountryCode("US")]


def _plaid_host() -> str:
    env = (settings.plaid_env or "sandbox").lower()
    if env == "production":
        return "https://production.plaid.com"
    if env == "development":
        return "https://development.plaid.com"
    return "https://sandbox.plaid.com"


@lru_cache
def get_plaid_api() -> plaid_api.PlaidApi:
    """Return a configured Plaid API client."""
    if not settings.plaid_client_id or not settings.plaid_secret:
        raise RuntimeError(
            "Plaid is not configured. Set PLAID_CLIENT_ID and PLAID_SECRET_SANDBOX in .env"
        )

    configuration = Configuration(
        host=_plaid_host(),
        api_key={
            "clientId": settings.plaid_client_id,
            "secret": settings.plaid_secret,
        },
    )
    api_client = ApiClient(configuration)
    return plaid_api.PlaidApi(api_client)


def create_link_token(user_id: UUID) -> str:
    """Create a Plaid Link token for investments-only connection."""
    client = get_plaid_api()
    request = LinkTokenCreateRequest(
        products=PLAID_PRODUCTS,
        client_name="RazorFin",
        country_codes=PLAID_COUNTRY_CODES,
        language="en",
        user=LinkTokenCreateRequestUser(client_user_id=str(user_id)),
    )
    response = client.link_token_create(request)
    return response["link_token"]


def exchange_public_token(public_token: str) -> dict[str, Any]:
    """Exchange a Link public_token for access_token and item_id."""
    client = get_plaid_api()
    request = ItemPublicTokenExchangeRequest(public_token=public_token)
    response = client.item_public_token_exchange(request)
    return {
        "access_token": response["access_token"],
        "item_id": response["item_id"],
    }


def get_investment_holdings(access_token: str) -> dict[str, Any]:
    """Fetch investment holdings from Plaid."""
    client = get_plaid_api()
    request = InvestmentsHoldingsGetRequest(access_token=access_token)
    response = client.investments_holdings_get(request)
    return response.to_dict() if hasattr(response, "to_dict") else dict(response)
