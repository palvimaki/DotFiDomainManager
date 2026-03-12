"""
Domain service — CRUD, flags, lifecycle, post-acquisition pipeline.

All side effects emit events.  No connector logic here.
"""
from __future__ import annotations
import json
import logging
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session
from sqlalchemy import select

from src.app.db import get_session
from src.app.events import emit
from src.app.models import Domain, Task

logger = logging.getLogger(__name__)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _now() -> datetime:
    return datetime.now(timezone.utc)


def get_or_create(session: Session, name: str) -> tuple[Domain, bool]:
    """Return (domain, created). Adds to session but does NOT commit."""
    domain = session.scalar(select(Domain).where(Domain.name == name))
    if domain:
        return domain, False
    domain = Domain(name=name, lifecycle_state="candidate", created_at=_now(), updated_at=_now())
    session.add(domain)
    session.flush()
    return domain, True


def get_by_name(session: Session, name: str) -> Optional[Domain]:
    return session.scalar(select(Domain).where(Domain.name == name))


# ── Flags ─────────────────────────────────────────────────────────────────────

def set_super_premium(domain_name: str, on: bool) -> None:
    with get_session() as session:
        d = get_by_name(session, domain_name)
        if not d:
            raise ValueError(f"Domain not found: {domain_name}")
        d.super_premium = on
        d.updated_at    = _now()
        emit(session, "super_premium_set",
             domain_name=domain_name,
             payload={"on": on})


def set_prune(domain_name: str, on: bool) -> None:
    with get_session() as session:
        d = get_by_name(session, domain_name)
        if not d:
            raise ValueError(f"Domain not found: {domain_name}")
        d.prune      = on
        d.updated_at = _now()
        emit(session, "prune_set",
             domain_name=domain_name,
             payload={"on": on})


def set_price(domain_name: str, eur: int) -> None:
    with get_session() as session:
        d = get_by_name(session, domain_name)
        if not d:
            raise ValueError(f"Domain not found: {domain_name}")
        old_price    = d.asking_price_eur
        d.asking_price_eur = eur
        d.updated_at = _now()
        emit(session, "price_set",
             domain_name=domain_name,
             payload={"old_eur": old_price, "new_eur": eur})


def set_tags(domain_name: str, tags: list[str]) -> None:
    with get_session() as session:
        d = get_by_name(session, domain_name)
        if not d:
            raise ValueError(f"Domain not found: {domain_name}")
        d.tags       = ",".join(t.strip() for t in tags)
        d.updated_at = _now()
        emit(session, "tags_set",
             domain_name=domain_name,
             payload={"tags": d.tags})


# ── Lifecycle ──────────────────────────────────────────────────────────────────

def set_lifecycle(session: Session, domain: Domain, state: str, payload: dict | None = None) -> None:
    old = domain.lifecycle_state
    domain.lifecycle_state = state
    domain.updated_at      = _now()
    emit(session, "lifecycle_changed",
         domain_name=domain.name,
         domain_id=domain.id,
         payload={"from": old, "to": state, **(payload or {})})


def mark_acquired(domain_name: str, handle: str, expires_at: Optional[datetime] = None) -> None:
    """Called when a domain is successfully registered or caught."""
    with get_session() as session:
        d, created = get_or_create(session, domain_name)
        d.lifecycle_state  = "acquired"
        d.acquired_at      = _now()
        d.registrar_handle = handle
        if expires_at:
            d.expires_at   = expires_at
        d.updated_at       = _now()
        emit(session, "domain_acquired",
             domain_name=domain_name,
             domain_id=d.id,
             payload={"handle": handle})
        # Queue the post-acquisition pipeline
        _queue_post_acquire(session, domain_name)


def _queue_post_acquire(session: Session, domain_name: str) -> None:
    """Queue post-acquisition tasks."""
    tasks = ["create_cf_zone", "apply_dns_template", "generate_lander"]
    for task_type in tasks:
        session.add(Task(
            task_type=task_type,
            domain_name=domain_name,
            status="pending",
            created_at=_now(),
            updated_at=_now(),
        ))
    emit(session, "post_acquire_queued",
         domain_name=domain_name,
         payload={"tasks": tasks})


def mark_catch_queued(domain_name: str, max_eur: Optional[float], note: str) -> None:
    """Record that a catch has been requested for the dropcatch provider."""
    with get_session() as session:
        d, _ = get_or_create(session, domain_name)
        if d.lifecycle_state == "candidate":
            d.lifecycle_state = "queued"
            d.updated_at      = _now()
        emit(session, "catch_queued",
             domain_name=domain_name,
             domain_id=d.id,
             payload={"max_eur": max_eur, "note": note})
        # Also add a task so the worker/catcher monitor can track it
        task = Task(
            task_type="catch_requested",
            domain_name=domain_name,
            payload_json=json.dumps({"max_eur": max_eur, "note": note}),
            status="pending",
            created_at=_now(),
            updated_at=_now(),
        )
        session.add(task)


# ── Inventory queries ─────────────────────────────────────────────────────────

def inventory(
    session: Session,
    filter_state: Optional[str] = None,
    page: int = 1,
    size: int = 25,
) -> tuple[list[Domain], int]:
    """Return (domains, total_count)."""
    q = select(Domain)

    filter_map = {
        "new":       lambda q: q.where(Domain.lifecycle_state.in_(["acquired", "provisioned", "lander_ready"])),
        "core":      lambda q: q.where(Domain.lifecycle_state == "core"),
        "probation": lambda q: q.where(Domain.lifecycle_state == "probation"),
        "prune":     lambda q: q.where(Domain.prune == True),
        "super":     lambda q: q.where(Domain.super_premium == True),
    }
    if filter_state in filter_map:
        q = filter_map[filter_state](q)
    elif filter_state:
        q = q.where(Domain.lifecycle_state == filter_state)

    # Exclude candidates (drop list history) from general inventory
    if not filter_state:
        q = q.where(Domain.lifecycle_state != "candidate")

    from sqlalchemy import func
    count_q = select(func.count()).select_from(q.subquery())
    total = session.scalar(count_q) or 0

    domains = session.scalars(
        q.order_by(Domain.acquired_at.desc().nullslast(), Domain.name)
         .offset((page - 1) * size)
         .limit(size)
    ).all()
    return list(domains), total


def search(
    session: Session,
    text: str,
    page: int = 1,
    size: int = 10,
) -> tuple[list[Domain], int]:
    """Substring search across name, tags, notes."""
    from sqlalchemy import or_, func
    pattern = f"%{text}%"
    q = select(Domain).where(
        or_(
            Domain.name.ilike(pattern),
            Domain.tags.ilike(pattern),
            Domain.notes.ilike(pattern),
        )
    )
    total = session.scalar(select(func.count()).select_from(q.subquery())) or 0
    domains = session.scalars(
        q.order_by(Domain.name)
         .offset((page - 1) * size)
         .limit(size)
    ).all()
    return list(domains), total
