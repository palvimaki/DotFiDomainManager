"""
Marketplace connector — abstract base class.

All marketplace connectors (Sedo, GoDaddy/Afternic, Dan.com, etc.)
implement this interface.  Telegram commands and services call these
methods without caring which marketplace is behind them.

To add a new marketplace:
  1. Subclass MarketplaceBase
  2. Implement all abstract methods
  3. Add settings to src/app/settings.py
  4. Register in MARKETPLACE_REGISTRY below
  5. Add env vars to .env.example

See docs/marketplaces.md for full guide.
"""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class Listing:
    """Normalised listing returned by any marketplace connector."""
    domain: str
    marketplace: str          # e.g. "sedo", "godaddy", "dan"
    price: float              # asking price
    currency: str = "EUR"
    min_price: Optional[float] = None
    fixed_price: bool = False
    status: str = "active"    # active | inactive | pending | error
    url: Optional[str] = None # public listing URL if available
    raw: dict = field(default_factory=dict)  # marketplace-specific data


class MarketplaceError(Exception):
    """Raised when a marketplace API call fails."""
    pass


class MarketplaceBase(ABC):
    """Interface every marketplace connector must implement."""

    name: str = "unknown"  # short slug, e.g. "sedo", "godaddy", "dan"

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True if the required API credentials are set."""
        ...

    @abstractmethod
    def list_domain(
        self,
        domain: str,
        price: float,
        *,
        min_price: Optional[float] = None,
        fixed_price: bool = False,
        currency: str = "EUR",
    ) -> Listing:
        """Create a new listing on the marketplace."""
        ...

    @abstractmethod
    def update_listing(
        self,
        domain: str,
        price: float,
        *,
        min_price: Optional[float] = None,
        fixed_price: bool = False,
    ) -> Listing:
        """Update an existing listing's price."""
        ...

    @abstractmethod
    def remove_listing(self, domain: str) -> None:
        """Remove a domain from the marketplace."""
        ...

    @abstractmethod
    def get_listing(self, domain: str) -> Optional[Listing]:
        """Get listing details. Returns None if not listed."""
        ...

    @abstractmethod
    def get_all_listings(self) -> list[Listing]:
        """Return all domains listed on this marketplace."""
        ...


# ── Registry ─────────────────────────────────────────────────────────────────

MARKETPLACE_REGISTRY: dict[str, type[MarketplaceBase]] = {}


def register_marketplace(cls: type[MarketplaceBase]) -> type[MarketplaceBase]:
    """Decorator to register a marketplace connector."""
    MARKETPLACE_REGISTRY[cls.name] = cls
    return cls


def get_marketplace(name: str) -> MarketplaceBase:
    """Instantiate a marketplace connector by name."""
    cls = MARKETPLACE_REGISTRY.get(name)
    if not cls:
        available = ", ".join(sorted(MARKETPLACE_REGISTRY.keys())) or "(none)"
        raise MarketplaceError(f"Unknown marketplace '{name}'. Available: {available}")
    instance = cls()
    if not instance.is_configured():
        raise MarketplaceError(
            f"Marketplace '{name}' is not configured. "
            f"Set the required environment variables in .env."
        )
    return instance


def get_configured_marketplaces() -> list[MarketplaceBase]:
    """Return instances of all marketplaces that have credentials configured."""
    result = []
    for cls in MARKETPLACE_REGISTRY.values():
        instance = cls()
        if instance.is_configured():
            result.append(instance)
    return result
