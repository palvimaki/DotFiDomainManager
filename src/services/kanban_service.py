"""Kanban service — minimal ops task board."""
from __future__ import annotations
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.app.db import get_session
from src.app.models import KanbanCard


def _now() -> datetime:
    return datetime.now(timezone.utc)

VALID_COLUMNS = {"todo", "doing", "done"}


def add_card(text: str) -> KanbanCard:
    with get_session() as session:
        card = KanbanCard(text=text, column="todo", created_at=_now(), updated_at=_now())
        session.add(card)
        session.flush()
        return card


def move_card(card_id: int, column: str) -> KanbanCard:
    if column not in VALID_COLUMNS:
        raise ValueError(f"Invalid column: {column}. Must be one of {VALID_COLUMNS}")
    with get_session() as session:
        card = session.get(KanbanCard, card_id)
        if not card:
            raise ValueError(f"Card {card_id} not found")
        card.column     = column
        card.updated_at = _now()
        return card


def list_cards(session: Session, column: str | None = None) -> list[KanbanCard]:
    q = select(KanbanCard).where(KanbanCard.archived == False).order_by(KanbanCard.created_at)
    if column:
        q = q.where(KanbanCard.column == column)
    return list(session.scalars(q).all())


def archive_card(card_id: int) -> None:
    with get_session() as session:
        card = session.get(KanbanCard, card_id)
        if card:
            card.archived   = True
            card.updated_at = _now()
