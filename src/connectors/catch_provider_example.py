"""
Example catch provider — delegates to local shell scripts.

This is a reference implementation showing how to connect an external
dropcatch/registration service. It spawns shell scripts that call your
provider's CLI tools and POST results back to the local API.

To use your own provider:
1. Copy this file and rename it (e.g. catch_provider_myservice.py)
2. Implement register() and catch() for your service's API
3. Update the provider loader in src/telegram/handlers_domains.py
4. Update scripts/register.sh and scripts/catch.sh if using the script approach

The key contract: after a successful catch/register, POST to the local API:
  POST http://localhost:8000/api/caught       {"domain": "example.fi"}
  POST http://localhost:8000/api/caught/failed {"domain": "example.fi"}
"""
from __future__ import annotations

import asyncio
import logging
import os

from src.connectors.catch_provider_base import AcquireResult, CatchProviderBase

logger = logging.getLogger(__name__)


class ScriptCatchProvider(CatchProviderBase):
    """
    Delegates to shell scripts on the local filesystem.

    Expects:
      - scripts/register.sh <account> <domain_sld>
      - scripts/catch.sh    <account> <domain_sld>

    The scripts should call your provider's tools and POST results to the API.
    See scripts/register.sh and scripts/catch.sh for the expected interface.
    """

    def __init__(self):
        self.scripts_dir = os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
            "scripts"
        )

    async def register(self, domain: str, **kwargs) -> AcquireResult:
        account = kwargs.get("account", "default")
        sld = domain.removesuffix(".fi")
        script = os.path.join(self.scripts_dir, "register.sh")

        if not os.path.isfile(script):
            return AcquireResult(
                success=False,
                domain=f"{sld}.fi",
                message=f"Script not found: {script}. See docs/providers.md",
            )

        logger.info("register: launching %s %s %s", script, account, sld)
        await asyncio.create_subprocess_exec(
            script, account, sld,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        return AcquireResult(
            success=True,
            domain=f"{sld}.fi",
            message="register script launched",
        )

    async def catch(self, domain: str, drop_time: str | None = None, **kwargs) -> AcquireResult:
        account = kwargs.get("account", "default")
        sld = domain.removesuffix(".fi")
        script = os.path.join(self.scripts_dir, "catch.sh")

        if not os.path.isfile(script):
            return AcquireResult(
                success=False,
                domain=f"{sld}.fi",
                message=f"Script not found: {script}. See docs/providers.md",
            )

        logger.info("catch: launching %s %s %s", script, account, sld)
        await asyncio.create_subprocess_exec(
            script, account, sld,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        return AcquireResult(
            success=True,
            domain=f"{sld}.fi",
            message="catch script launched",
        )
