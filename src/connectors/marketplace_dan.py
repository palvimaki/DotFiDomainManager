"""
Dan.com marketplace connector.

API: REST, JSON
Base URL: https://dan.com/api/v1
Auth: Authorization: Token <API_TOKEN>

Dan.com is popular for domain aftermarket sales with a built-in
installment payment system.

Environment variables (set in .env):
  DAN_API_TOKEN   — API token from dan.com account settings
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

DAN_BASE = "https://dan.com/api/v1"


class DanError(MarketplaceError):
    pass


def _headers() -> dict[str, str]:
    return {
        "Authorization": f"Token {settings.dan_api_token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def _ensure_tld(domain: str) -> str:
    if "." not in domain:
        domain += ".fi"
    return domain


def _request(method: str, path: str, **kwargs) -> dict | list | None:
    url = f"{DAN_BASE}{path}"
    try:
        resp = httpx.request(method, url, headers=_headers(), timeout=30, **kwargs)
    except httpx.HTTPError as exc:
        raise DanError(f"HTTP error: {exc}") from exc

    if resp.status_code == 204:
        return None
    if resp.status_code == 404:
        return None

    if resp.status_code >= 400:
        try:
            err = resp.json()
            msg = err.get("error", err.get("message", resp.text))
        except Exception:
            msg = resp.text
        raise DanError(f"Dan.com API {resp.status_code}: {msg}")

    if not resp.text:
        return None
    return resp.json()


@register_marketplace
class DanMarketplace(MarketplaceBase):
    name = "dan"

    def is_configured(self) -> bool:
        return bool(settings.dan_api_token)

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
            "name": domain,
            "buy_now_price": price,
            "currency": currency.lower(),
        }
        if min_price:
            payload["min_offer_price"] = min_price

        data = _request("POST", "/domains", json=payload) or {}
        logger.info("Dan.com: listed %s at %s %.0f", domain, currency, price)

        return Listing(
            domain=domain, marketplace="dan", price=price,
            currency=currency, min_price=min_price, fixed_price=fixed_price,
            url=f"https://dan.com/buy-domain/{domain}",
            raw=data,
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
        payload = {"buy_now_price": price}
        if min_price:
            payload["min_offer_price"] = min_price

        data = _request("PUT", f"/domains/{domain}", json=payload) or {}
        logger.info("Dan.com: updated %s -> %.0f", domain, price)

        return Listing(
            domain=domain, marketplace="dan", price=price,
            min_price=min_price, fixed_price=fixed_price,
            url=f"https://dan.com/buy-domain/{domain}",
            raw=data,
        )

    def remove_listing(self, domain: str) -> None:
        domain = _ensure_tld(domain)
        _request("DELETE", f"/domains/{domain}")
        logger.info("Dan.com: removed %s", domain)

    def get_listing(self, domain: str) -> Optional[Listing]:
        domain = _ensure_tld(domain)
        data = _request("GET", f"/domains/{domain}")
        if not data:
            return None
        return Listing(
            domain=domain,
            marketplace="dan",
            price=float(data.get("buy_now_price", 0)),
            currency=data.get("currency", "eur").upper(),
            min_price=float(data.get("min_offer_price", 0)) or None,
            status="active",
            url=f"https://dan.com/buy-domain/{domain}",
            raw=data,
        )

    def get_all_listings(self) -> list[Listing]:
        data = _request("GET", "/domains")
        if not data or not isinstance(data, list):
            return []
        results = []
        for item in data:
            d = item.get("name", "")
            if not d:
                continue
            results.append(Listing(
                domain=d,
                marketplace="dan",
                price=float(item.get("buy_now_price", 0)),
                currency=item.get("currency", "eur").upper(),
                min_price=float(item.get("min_offer_price", 0)) or None,
                status="active",
                url=f"https://dan.com/buy-domain/{d}",
                raw=item,
            ))
        logger.info("Dan.com: account has %d listings", len(results))
        return results
