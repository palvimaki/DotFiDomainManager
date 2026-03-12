"""
Abstract base class for domain catch/register providers.

Implement this interface to connect your own dropcatch or registration service.
The system calls these methods from the Telegram /catch and /register commands
and from the scheduled drop pipeline.

See catch_provider_example.py for a reference implementation using shell scripts.
"""
from __future__ import annotations

import abc
from dataclasses import dataclass


@dataclass
class AcquireResult:
    """Result of a catch or register attempt."""
    success: bool
    domain: str          # FQDN, e.g. "example.fi"
    message: str = ""    # Human-readable status message
    provider_id: str = ""  # Provider-specific reference ID


class CatchProviderBase(abc.ABC):
    """
    Interface for domain acquisition providers.

    Implement register() for available domains and catch() for dropping domains.
    Both methods should be non-blocking (fire-and-forget is fine — results come
    back via the POST /api/caught webhook).

    The provider is responsible for:
    1. Submitting the registration/catch to the upstream service
    2. Calling back to the local API on success/failure:
       - POST /api/caught          {"domain": "example.fi"}
       - POST /api/caught/failed   {"domain": "example.fi"}

    The API handles everything after that (Telegram notification, Cloudflare zone,
    DNS template, lander generation, nameserver update).
    """

    @abc.abstractmethod
    async def register(self, domain: str, **kwargs) -> AcquireResult:
        """
        Register an available domain.

        Args:
            domain: SLD without .fi suffix (e.g. "example")
            **kwargs: Provider-specific options (e.g. registrar account, priority)

        Returns:
            AcquireResult with success status.
            For async providers that call back via webhook, return
            AcquireResult(success=True, domain="example.fi", message="submitted")
            and let the webhook handle the final result.
        """
        ...

    @abc.abstractmethod
    async def catch(self, domain: str, drop_time: str | None = None, **kwargs) -> AcquireResult:
        """
        Catch a dropping domain at the exact drop time.

        Args:
            domain: SLD without .fi suffix (e.g. "example")
            drop_time: ISO datetime of the expected drop (e.g. "2026-03-26T12:54:44")
            **kwargs: Provider-specific options

        Returns:
            AcquireResult with success status.
        """
        ...

    async def get_drop_time(self, domain: str) -> str | None:
        """
        Look up the exact drop time for a domain.

        Optional — return None if your provider doesn't support this.
        The Traficom OData API can be used as a fallback.
        """
        return None

    async def set_nameservers(self, domain: str, ns1: str, ns2: str, **kwargs) -> bool:
        """
        Set nameservers for a domain via the registrar.

        Optional — return False if not supported.
        The system will fall back to Traficom EPP if available.
        """
        return False
