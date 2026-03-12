"""
Lander engine — host-header routing middleware.

Incoming requests are inspected:
  - If Host matches a known lander domain  → serve lander HTML
  - POST /lead on a lander domain          → capture lead
  - Otherwise                              → pass through to FastAPI routes

The domain list is cached from DB and refreshed every 60 seconds.
"""
import logging
import time
from typing import Optional

from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select

from src.app.db import get_session
from src.app.models import Domain

logger = logging.getLogger(__name__)

_domain_cache: set[str]  = set()
_cache_ts: float         = 0.0
CACHE_TTL                = 60.0  # seconds


def _refresh_cache() -> None:
    global _domain_cache, _cache_ts
    now = time.monotonic()
    if now - _cache_ts < CACHE_TTL:
        return
    try:
        with get_session() as session:
            names = session.scalars(
                select(Domain.name).where(
                    Domain.lifecycle_state.in_(
                        ["provisioned", "lander_ready", "core", "probation"]
                    )
                )
            ).all()
        _domain_cache = {n.lower() for n in names}
        _cache_ts     = now
    except Exception as exc:
        logger.warning("Lander cache refresh failed: %s", exc)


def is_lander_host(host: str) -> bool:
    _refresh_cache()
    clean = host.lower().split(":")[0].removeprefix("www.")
    return clean in _domain_cache


async def handle_lander_get(request: Request, domain: str) -> HTMLResponse:
    from src.services.lander_service import render
    with get_session() as session:
        html = render(domain, session)
    if html is None:
        return HTMLResponse("<h1>Domain not found</h1>", status_code=404)
    return HTMLResponse(html)


async def handle_lander_post_lead(request: Request, domain: str) -> HTMLResponse:
    from src.services.lead_service import create_lead
    form = await request.form()
    name    = str(form.get("name", "")).strip()
    email   = str(form.get("email", "")).strip()
    message = str(form.get("message", "")).strip()

    if not name or not email or not message:
        return HTMLResponse("<p>Täytä kaikki kentät.</p>", status_code=400)

    try:
        create_lead(domain, name, email, message)
    except Exception as exc:
        logger.error("Lead create failed: %s", exc)
        return HTMLResponse("<p>Virhe tallennuksessa. Yritä uudelleen.</p>", status_code=500)

    return HTMLResponse(
        f"<html><body style='font-family:sans-serif;max-width:600px;margin:4rem auto;'>"
        f"<h2>Kiitos yhteydenotostasi!</h2>"
        f"<p>Olemme vastaanottaneet tarjouspyyntösi verkkotunnukselle <strong>{domain}</strong>. "
        f"Palaamme asiaan pian.</p>"
        f"<p><a href='https://{domain}/'>← Takaisin</a></p>"
        f"</body></html>"
    )
