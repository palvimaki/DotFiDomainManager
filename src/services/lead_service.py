"""
Lead service — capture, store, notify (email + Telegram).
"""
from __future__ import annotations
import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.app.db import get_session
from src.app.events import emit
from src.app.models import Domain, Lead

logger = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def create_lead(domain_name: str, name: str, email: str, message: str) -> Lead:
    """Store lead and fire email + Telegram notifications."""
    with get_session() as session:
        domain = session.scalar(select(Domain).where(Domain.name == domain_name))

        lead = Lead(
            domain_id=domain.id if domain else None,
            domain_name=domain_name,
            name=name,
            email=email,
            message=message,
            status="new",
            created_at=_now(),
            updated_at=_now(),
        )
        session.add(lead)
        session.flush()
        emit(session, "lead_received",
             domain_name=domain_name,
             payload={"lead_id": lead.id, "name": name, "email": email})

    # Notifications (outside session; non-critical)
    _notify(domain_name, name, email, message)
    return lead


def _notify(domain_name: str, name: str, email: str, message: str) -> None:
    try:
        from src.connectors.emailer import notify_lead
        notify_lead(domain_name, name, email, message)
    except Exception as exc:
        logger.warning("Lead email failed: %s", exc)

    try:
        from src.connectors.telegram_bot import send_message, bold, escape_html
        text = (
            f"📬 Uusi tarjouspyyntö — {bold(domain_name)}\n"
            f"Nimi:    {escape_html(name)}\n"
            f"Email:   {escape_html(email)}\n"
            f"Viesti:  {escape_html(message[:200])}"
        )
        send_message(text)
    except Exception as exc:
        logger.warning("Lead Telegram notify failed: %s", exc)


def get_leads(session: Session, domain_name: str | None = None, limit: int = 10) -> list[Lead]:
    q = select(Lead).order_by(Lead.created_at.desc()).limit(limit)
    if domain_name:
        q = q.where(Lead.domain_name == domain_name)
    return list(session.scalars(q).all())


def update_lead(lead_id: int, status: str | None = None, note: str | None = None) -> Lead:
    with get_session() as session:
        lead = session.get(Lead, lead_id)
        if not lead:
            raise ValueError(f"Lead {lead_id} not found")
        if status:
            lead.status = status
        if note is not None:
            lead.note = note
        lead.updated_at = _now()
        emit(session, "lead_updated",
             domain_name=lead.domain_name,
             payload={"lead_id": lead_id, "status": status, "note": note})
    return lead
