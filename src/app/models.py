"""
SQLAlchemy 2.0 ORM models for dotfi.
All tables use integer PKs; UUIDs avoided to keep phone-friendly IDs short.
"""
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    BigInteger, Boolean, DateTime, Float, ForeignKey,
    Integer, String, Text, func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


# ── Domains ──────────────────────────────────────────────────────────────────

class Domain(Base):
    """Core domain record. One row per domain ever seen or owned."""
    __tablename__ = "domains"

    id:              Mapped[int]            = mapped_column(Integer, primary_key=True, autoincrement=True)
    name:            Mapped[str]            = mapped_column(String(253), unique=True, nullable=False, index=True)

    # Lifecycle state (see docs/05_domain_lifecycle.md)
    lifecycle_state: Mapped[str]            = mapped_column(String(32), nullable=False, default="candidate")
    # candidate | queued | acquired | provisioned | lander_ready | core | probation | prune | sold

    # Registry status from Traficom (active / expired / deleted / transferPending / …)
    registry_status: Mapped[Optional[str]]  = mapped_column(String(32), nullable=True)

    # Flags
    super_premium:   Mapped[bool]           = mapped_column(Boolean, nullable=False, default=False)
    prune:           Mapped[bool]           = mapped_column(Boolean, nullable=False, default=False)

    # Pricing
    asking_price_eur: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Lander mode: basic | rich
    lander_mode:     Mapped[str]            = mapped_column(String(16), nullable=False, default="basic")

    # Tags: comma-separated, e.g. "geo,brandable,premium"
    tags:            Mapped[Optional[str]]  = mapped_column(String(500), nullable=True)
    notes:           Mapped[Optional[str]]  = mapped_column(Text, nullable=True)

    # Cloudflare zone
    cf_zone_id:      Mapped[Optional[str]]  = mapped_column(String(64), nullable=True)
    cf_ns_set:       Mapped[bool]           = mapped_column(Boolean, nullable=False, default=False)

    # Traficom handle (returned on registration)
    registrar_handle: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)

    # Dates
    acquired_at:     Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at:      Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    drop_date:       Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at:      Mapped[datetime]           = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at:      Mapped[datetime]           = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    # Relationships
    score:           Mapped[Optional["DomainScore"]]   = relationship("DomainScore", back_populates="domain", uselist=False, cascade="all, delete-orphan")
    lander_content:  Mapped[Optional["LanderContent"]] = relationship("LanderContent", back_populates="domain", uselist=False, cascade="all, delete-orphan")
    leads:           Mapped[list["Lead"]]               = relationship("Lead", back_populates="domain_ref", cascade="all, delete-orphan")
    events:          Mapped[list["Event"]]               = relationship("Event", back_populates="domain_ref", cascade="all, delete-orphan")

    def __repr__(self) -> str:
        return f"<Domain {self.name} [{self.lifecycle_state}]>"


# ── Domain scores ─────────────────────────────────────────────────────────────

class DomainScore(Base):
    """Evaluation scores — one row per domain (upsert on re-evaluation)."""
    __tablename__ = "domain_scores"

    id:            Mapped[int]            = mapped_column(Integer, primary_key=True, autoincrement=True)
    domain_id:     Mapped[int]            = mapped_column(Integer, ForeignKey("domains.id", ondelete="CASCADE"), unique=True, nullable=False)

    pattern_class: Mapped[str]            = mapped_column(String(16), nullable=False)
    # LL | LLL | LLLL | NN | NNN | LLLL_word | word | brandable | other

    length:        Mapped[int]            = mapped_column(Integer, nullable=False)

    # Component scores (0–100)
    score_pattern: Mapped[float]          = mapped_column(Float, nullable=False, default=0.0)
    score_length:  Mapped[float]          = mapped_column(Float, nullable=False, default=0.0)
    score_dict:    Mapped[float]          = mapped_column(Float, nullable=False, default=0.0)
    score_cpc:     Mapped[float]          = mapped_column(Float, nullable=False, default=0.0)
    score_pronounce: Mapped[float]        = mapped_column(Float, nullable=False, default=0.0)

    # Composite catch/keep scores
    score_catch:   Mapped[float]          = mapped_column(Float, nullable=False, default=0.0)
    score_keep:    Mapped[float]          = mapped_column(Float, nullable=False, default=0.0)

    # Optional LLM ranker output
    score_llm:     Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    llm_notes:     Mapped[Optional[str]]   = mapped_column(Text, nullable=True)

    # Legal flags
    legal_prh_hit:  Mapped[bool]           = mapped_column(Boolean, nullable=False, default=False)
    legal_ytj_hit:  Mapped[bool]           = mapped_column(Boolean, nullable=False, default=False)
    legal_notes:    Mapped[Optional[str]]  = mapped_column(Text, nullable=True)

    scored_at:     Mapped[datetime]        = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    domain:        Mapped["Domain"]        = relationship("Domain", back_populates="score")

    def __repr__(self) -> str:
        return f"<DomainScore {self.domain_id} catch={self.score_catch:.1f} keep={self.score_keep:.1f}>"


# ── Lander content ────────────────────────────────────────────────────────────

class LanderContent(Base):
    """Generated lander content for a domain."""
    __tablename__ = "lander_content"

    id:               Mapped[int]            = mapped_column(Integer, primary_key=True, autoincrement=True)
    domain_id:        Mapped[int]            = mapped_column(Integer, ForeignKey("domains.id", ondelete="CASCADE"), unique=True, nullable=False)

    mode:             Mapped[str]            = mapped_column(String(16), nullable=False, default="basic")
    title:            Mapped[str]            = mapped_column(String(200), nullable=False, default="")
    h1:               Mapped[str]            = mapped_column(String(200), nullable=False, default="")
    blurb:            Mapped[str]            = mapped_column(Text, nullable=False, default="")
    meta_description: Mapped[str]            = mapped_column(String(300), nullable=False, default="")
    asking_price_eur: Mapped[Optional[int]]  = mapped_column(Integer, nullable=True)
    plugins_json:     Mapped[Optional[str]]  = mapped_column(Text, nullable=True)  # JSON array of plugin names

    generated_at:     Mapped[datetime]       = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at:       Mapped[datetime]       = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    domain:           Mapped["Domain"]       = relationship("Domain", back_populates="lander_content")


# ── Leads ─────────────────────────────────────────────────────────────────────

class Lead(Base):
    """Inquiry submitted through a domain lander."""
    __tablename__ = "leads"

    id:         Mapped[int]            = mapped_column(Integer, primary_key=True, autoincrement=True)
    domain_id:  Mapped[Optional[int]]  = mapped_column(Integer, ForeignKey("domains.id", ondelete="SET NULL"), nullable=True)
    domain_name: Mapped[str]           = mapped_column(String(253), nullable=False, index=True)

    name:       Mapped[str]            = mapped_column(String(200), nullable=False)
    email:      Mapped[str]            = mapped_column(String(254), nullable=False)
    message:    Mapped[str]            = mapped_column(Text, nullable=False)

    # new | replied | won | lost
    status:     Mapped[str]            = mapped_column(String(16), nullable=False, default="new")
    note:       Mapped[Optional[str]]  = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime]       = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime]       = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    domain_ref: Mapped[Optional["Domain"]] = relationship("Domain", back_populates="leads")


# ── Signals ───────────────────────────────────────────────────────────────────

class Signal(Base):
    """External signals: marketplace views, CPC updates, manual notes."""
    __tablename__ = "signals"

    id:           Mapped[int]  = mapped_column(Integer, primary_key=True, autoincrement=True)
    domain_name:  Mapped[str]  = mapped_column(String(253), nullable=False, index=True)
    signal_type:  Mapped[str]  = mapped_column(String(32), nullable=False)
    source:       Mapped[str]  = mapped_column(String(64), nullable=False, default="manual")
    payload_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    signal_date:  Mapped[datetime]      = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


# ── Tasks ─────────────────────────────────────────────────────────────────────

class Task(Base):
    """Worker task queue. Workers pick up pending tasks, mark done/failed."""
    __tablename__ = "tasks"

    id:           Mapped[int]  = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_type:    Mapped[str]  = mapped_column(String(64), nullable=False, index=True)
    # on_domain_acquired | create_cf_zone | apply_dns_template | generate_lander | ...

    domain_name:  Mapped[Optional[str]] = mapped_column(String(253), nullable=True, index=True)
    payload_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # pending | running | done | failed
    status:       Mapped[str]  = mapped_column(String(16), nullable=False, default="pending", index=True)
    retries:      Mapped[int]  = mapped_column(Integer, nullable=False, default=0)
    error_msg:    Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at:   Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at:   Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


# ── Events (append-only audit log) ───────────────────────────────────────────

class Event(Base):
    """Append-only audit log. Never update or delete rows here."""
    __tablename__ = "events"

    id:           Mapped[int]  = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    event_type:   Mapped[str]  = mapped_column(String(64), nullable=False, index=True)

    domain_id:    Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("domains.id", ondelete="SET NULL"), nullable=True)
    domain_name:  Mapped[Optional[str]] = mapped_column(String(253), nullable=True, index=True)

    payload_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at:   Mapped[datetime]      = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    domain_ref:   Mapped[Optional["Domain"]] = relationship("Domain", back_populates="events")

    def __repr__(self) -> str:
        return f"<Event {self.event_type} {self.domain_name} @ {self.created_at}>"


# ── Kanban cards ──────────────────────────────────────────────────────────────

class KanbanCard(Base):
    """Lightweight Kanban for ops tasks."""
    __tablename__ = "kanban_cards"

    id:         Mapped[int]  = mapped_column(Integer, primary_key=True, autoincrement=True)
    text:       Mapped[str]  = mapped_column(Text, nullable=False)
    column:     Mapped[str]  = mapped_column(String(16), nullable=False, default="todo")
    # todo | doing | done

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)
    archived:   Mapped[bool]     = mapped_column(Boolean, nullable=False, default=False)
