"""
Append-only event emitter.

Every side-effect in the system should call emit() with a descriptive
event_type.  Convention:
  <noun>_<verb>          e.g.  domain_acquired, zone_created
  <job>_started / ok / fail
"""
import json
import logging
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from src.app.models import Event

logger = logging.getLogger(__name__)


def emit(
    session: Session,
    event_type: str,
    *,
    domain_name: Optional[str] = None,
    domain_id:   Optional[int] = None,
    payload:     Optional[dict[str, Any]] = None,
) -> Event:
    ev = Event(
        event_type=event_type,
        domain_name=domain_name,
        domain_id=domain_id,
        payload_json=json.dumps(payload, default=str) if payload else None,
        created_at=datetime.now(timezone.utc),
    )
    session.add(ev)
    session.flush()  # get id without committing the outer transaction
    logger.info("event %s domain=%s id=%s", event_type, domain_name, ev.id)
    return ev
