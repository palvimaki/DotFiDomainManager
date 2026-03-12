"""
GoDaddy / Afternic marketplace connector.

Afternic is owned by GoDaddy and uses the same API.
Listing on GoDaddy Aftermarket automatically syndicates to Afternic
and the GoDaddy domain search.

API: REST, JSON
Base URL: https://api.godaddy.com
Auth: Authorization: sso-key {KEY}:{SECRET}

Environment variables (set in .env):
  GODADDY_API_KEY      — API key from developer.godaddy.com
  GODADDY_API_SECRET   — API secret
  GODADDY_API_ENV      — "production" (default) or "ote" for testing
"""
from __future__ import annotations

import logging
from typing import Optional

import httpx

from src.app.settings import settings
from src.connectors.marketplace_base import (
    Listing, MarketplaceBase, MarketplaceError, register_marketplace,
)

logger = logging.getLogger(__name__)

_BASE_URLS = {
    "production": "https://api.godaddy.com",
    "ote":        "https://api.ote-godaddy.com",
}


class GoDaddyError(MarketplaceError):
    pass


def _base_url() -> str:
    return _BASE_URLS.get(settings.godaddy_api_env, _BASE_URLS["production"])


def _headers() -> dict[str, str]:
    return {
        "Authorization": f"sso-key {settings.godaddy_api_key}:{settings.godaddy_api_secret}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def _ensure_tld(domain: str) -> str:
    if "." not in domain:
        domain += ".fi"
    return domain


def _request(method: str, path: str, **kwargs) -> dict | list | None:
    url = f"{_base_url()}{path}"
    try:
        resp = httpx.request(method, url, headers=_headers(), timeout=30, **kwargs)
    except httpx.HTTPError as exc:
        raise GoDaddyError(f"HTTP error: {exc}") from exc

    if resp.status_code == 204:
        return None
    if resp.status_code == 404:
        return None

    if resp.status_code >= 400:
        try:
            err = resp.json()
            msg = err.get("message", err.get("code", resp.text))
        except Exception:
            msg = resp.text
        raise GoDaddyError(f"GoDaddy API {resp.status_code}: {msg}")

    if not resp.text:
        return None
    return resp.json()


@register_marketplace
class GoDaddyMarketplace(MarketplaceBase):
    name = "godaddy"

    def is_configured(self) -> bool:
        return bool(settings.godaddy_api_key and settings.godaddy_api_secret)

    def list_domain(
        self,
        domain: str,
        price: float,
        *,
        min_price: Optional[float] = None,
        fixed_price: bool = False,
        currency: str = "EUR",
    ) -> Listing:
        domain = _ensure_tld(domain)
        payload = {
            "price": int(price * 100),  # GoDaddy uses minor units (cents)
            "currency": currency,
        }

        _request("POST", f"/v1/domains/{domain}/listings", json=payload)
        logger.info("GoDaddy: listed %s at %s %.0f", domain, currency, price)

        return Listing(
            domain=domain, marketplace="godaddy", price=price,
            currency=currency, fixed_price=fixed_price,
            url=f"https://www.godaddy.com/domainsearch/find?domainToCheck={domain}",
        )

    def update_listing(
        self,
        domain: str,
        price: float,
        *,
        min_price: Optional[float] = None,
        fixed_price: bool = False,
    ) -> Listing:
        domain = _ensure_tld(domain)
        payload = {
            "price": int(price * 100),
        }

        _request("PUT", f"/v1/domains/{domain}/listings", json=payload)
        logger.info("GoDaddy: updated %s -> %.0f", domain, price)

        return Listing(
            domain=domain, marketplace="godaddy", price=price,
            fixed_price=fixed_price,
            url=f"https://www.godaddy.com/domainsearch/find?domainToCheck={domain}",
        )

    def remove_listing(self, domain: str) -> None:
        domain = _ensure_tld(domain)
        _request("DELETE", f"/v1/domains/{domain}/listings")
        logger.info("GoDaddy: removed %s", domain)

    def get_listing(self, domain: str) -> Optional[Listing]:
        domain = _ensure_tld(domain)
        data = _request("GET", f"/v1/domains/{domain}/listings")
        if not data:
            return None
        return Listing(
            domain=domain,
            marketplace="godaddy",
            price=data.get("price", 0) / 100,
            currency=data.get("currency", "EUR"),
            status="active" if data.get("status") == "ACTIVE" else "inactive",
            url=f"https://www.godaddy.com/domainsearch/find?domainToCheck={domain}",
            raw=data,
        )

    def get_all_listings(self) -> list[Listing]:
        data = _request("GET", "/v1/domains/listings")
        if not data or not isinstance(data, list):
            return []
        results = []
        for item in data:
            d = item.get("domain", "")
            if not d:
                continue
            results.append(Listing(
                domain=d,
                marketplace="godaddy",
                price=item.get("price", 0) / 100,
                currency=item.get("currency", "EUR"),
                status="active" if item.get("status") == "ACTIVE" else "inactive",
                url=f"https://www.godaddy.com/domainsearch/find?domainToCheck={d}",
                raw=item,
            ))
        logger.info("GoDaddy: account has %d listings", len(results))
        return results
