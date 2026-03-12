"""
dotfi — FastAPI application.

Routing logic:
  1. Host header check: if request is for a lander domain → serve lander
  2. POST /lead on a lander domain → capture lead
  3. All other requests → standard FastAPI routes (API + health)
"""
from __future__ import annotations
import logging

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse

from src.app.settings import settings

logger = logging.getLogger(__name__)

app = FastAPI(title="dotfi", docs_url="/api/docs", redoc_url=None)


# ── Lander middleware ──────────────────────────────────────────────────────────

@app.middleware("http")
async def lander_router(request: Request, call_next):
    host = request.headers.get("host", "").lower().split(":")[0]
    # Never intercept requests for the ops/API hostname
    if host == settings.api_hostname.lower() or host in ("localhost", "127.0.0.1"):
        return await call_next(request)

    from src.lander.engine import is_lander_host, handle_lander_get, handle_lander_post_lead

    if is_lander_host(host):
        domain = host.removeprefix("www.")
        if request.method == "POST" and request.url.path == "/lead":
            return await handle_lander_post_lead(request, domain)
        if request.method == "GET":
            return await handle_lander_get(request, domain)

    return await call_next(request)


# ── Health + root ──────────────────────────────────────────────────────────────

@app.get("/healthz", response_class=PlainTextResponse, tags=["ops"])
def healthz():
    return "ok"


@app.get("/", response_class=PlainTextResponse, tags=["ops"])
def root():
    return "dotfi"


# ── Domain inventory API ───────────────────────────────────────────────────────

@app.get("/api/domains", tags=["domains"])
def api_domains(filter: str | None = None, page: int = 1, size: int = 25):
    from src.app.db import get_session
    from src.services.domain_service import inventory
    with get_session() as session:
        domains, total = inventory(session, filter_state=filter, page=page, size=size)
        return {
            "total": total,
            "page":  page,
            "size":  size,
            "items": [
                {
                    "name":            d.name,
                    "lifecycle_state": d.lifecycle_state,
                    "super_premium":   d.super_premium,
                    "prune":           d.prune,
                    "asking_price_eur": d.asking_price_eur,
                    "tags":            d.tags,
                    "expires_at":      d.expires_at.isoformat() if d.expires_at else None,
                }
                for d in domains
            ],
        }


@app.get("/api/domains/{name}", tags=["domains"])
def api_domain_detail(name: str):
    from src.app.db import get_session
    from src.app.models import Domain
    from sqlalchemy import select
    with get_session() as session:
        d = session.scalar(select(Domain).where(Domain.name == name))
        if not d:
            return JSONResponse({"error": "not found"}, status_code=404)
        score = d.score
        return {
            "name":             d.name,
            "lifecycle_state":  d.lifecycle_state,
            "registry_status":  d.registry_status,
            "super_premium":    d.super_premium,
            "prune":            d.prune,
            "asking_price_eur": d.asking_price_eur,
            "lander_mode":      d.lander_mode,
            "tags":             d.tags,
            "notes":            d.notes,
            "cf_zone_id":       d.cf_zone_id,
            "acquired_at":      d.acquired_at.isoformat() if d.acquired_at else None,
            "expires_at":       d.expires_at.isoformat() if d.expires_at else None,
            "score": {
                "pattern_class": score.pattern_class,
                "score_catch":   score.score_catch,
                "score_keep":    score.score_keep,
                "score_llm":     score.score_llm,
                "llm_notes":     score.llm_notes,
                "legal_prh_hit": score.legal_prh_hit,
                "legal_ytj_hit": score.legal_ytj_hit,
            } if score else None,
        }


# ── Catch intake API ──────────────────────────────────────────────────────────
#
# Called by the catch/register scripts after success or failure.
# Simple shared-secret auth via X-Api-Key header (set CATCH_API_KEY in .env).

from pydantic import BaseModel

class CatchPayload(BaseModel):
    domain:  str
    company: str = ""

def _check_api_key(request: Request) -> bool:
    import os
    key = os.getenv("CATCH_API_KEY", "")
    if not key:
        return True  # not configured — only safe on localhost
    return request.headers.get("X-Api-Key", "") == key


@app.post("/api/caught/attempt", tags=["catch"])
async def api_caught_attempt(payload: CatchPayload, request: Request):
    """Catch attempt starting. Records event for audit trail."""
    if not _check_api_key(request):
        return JSONResponse({"error": "unauthorized"}, status_code=401)

    domain = payload.domain if payload.domain.endswith(".fi") else payload.domain + ".fi"

    from src.app.db import get_session
    from src.app.events import emit
    with get_session() as session:
        emit(session, "catch_attempt",
             domain_name=domain,
             payload={"company": payload.company})

    logger.info("catch_attempt: %s company=%s", domain, payload.company)
    return {"ok": True}


@app.post("/api/caught", tags=["catch"])
async def api_caught(payload: CatchPayload, request: Request):
    """Domain successfully caught. Triggers full post-acquisition pipeline."""
    if not _check_api_key(request):
        return JSONResponse({"error": "unauthorized"}, status_code=401)

    domain = payload.domain if payload.domain.endswith(".fi") else payload.domain + ".fi"

    from src.services.domain_service import mark_acquired
    from src.app.settings import settings
    mark_acquired(domain, handle=settings.traficom_registrar_handle)

    try:
        from src.connectors.telegram_bot import send_message
        sld     = domain.removesuffix(".fi")
        company = f" ({payload.company})" if payload.company else ""
        send_message(
            f"🎣 <b>Caught {domain}</b>{company}\n\n"
            f"CF zone + DNS + lander queued.\n"
            f"Set Sedo price (fixed, min €2500):\n"
            f"<code>/sedo {sld} 2500</code>"
        )
    except Exception:
        pass

    logger.info("caught: %s company=%s", domain, payload.company)
    return {"ok": True, "domain": domain}


@app.post("/api/caught/failed", tags=["catch"])
async def api_caught_failed(payload: CatchPayload, request: Request):
    """Catch attempt failed. Records event and alerts Telegram."""
    if not _check_api_key(request):
        return JSONResponse({"error": "unauthorized"}, status_code=401)

    domain = payload.domain if payload.domain.endswith(".fi") else payload.domain + ".fi"

    from src.app.db import get_session
    from src.app.events import emit
    with get_session() as session:
        emit(session, "catch_failed",
             domain_name=domain,
             payload={"company": payload.company})

    try:
        from src.connectors.telegram_bot import send_message
        company = f" ({payload.company})" if payload.company else ""
        send_message(f"❌ Failed to catch <code>{domain}</code>{company}")
    except Exception:
        pass

    logger.info("catch_failed: %s company=%s", domain, payload.company)
    return {"ok": True, "domain": domain}


# ── Events log API ─────────────────────────────────────────────────────────────

@app.get("/api/events", tags=["ops"])
def api_events(domain: str | None = None, limit: int = 50):
    from src.app.db import get_session
    from src.app.models import Event
    from sqlalchemy import select
    with get_session() as session:
        q = select(Event).order_by(Event.created_at.desc()).limit(limit)
        if domain:
            q = q.where(Event.domain_name == domain)
        events = session.scalars(q).all()
        return [
            {
                "id":           e.id,
                "event_type":   e.event_type,
                "domain_name":  e.domain_name,
                "payload_json": e.payload_json,
                "created_at":   e.created_at.isoformat(),
            }
            for e in events
        ]
