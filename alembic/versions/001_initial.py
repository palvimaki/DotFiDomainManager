"""Initial schema

Revision ID: 001
Revises:
Create Date: 2026-02-23
"""
from alembic import op
import sqlalchemy as sa

revision = "001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "domains",
        sa.Column("id",               sa.Integer(),     primary_key=True, autoincrement=True),
        sa.Column("name",             sa.String(253),   nullable=False),
        sa.Column("lifecycle_state",  sa.String(32),    nullable=False, server_default="candidate"),
        sa.Column("registry_status",  sa.String(32),    nullable=True),
        sa.Column("super_premium",    sa.Boolean(),     nullable=False, server_default="false"),
        sa.Column("prune",            sa.Boolean(),     nullable=False, server_default="false"),
        sa.Column("asking_price_eur", sa.Integer(),     nullable=True),
        sa.Column("lander_mode",      sa.String(16),    nullable=False, server_default="basic"),
        sa.Column("tags",             sa.String(500),   nullable=True),
        sa.Column("notes",            sa.Text(),        nullable=True),
        sa.Column("cf_zone_id",       sa.String(64),    nullable=True),
        sa.Column("cf_ns_set",        sa.Boolean(),     nullable=False, server_default="false"),
        sa.Column("registrar_handle", sa.String(64),    nullable=True),
        sa.Column("acquired_at",      sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at",       sa.DateTime(timezone=True), nullable=True),
        sa.Column("drop_date",        sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at",       sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at",       sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_domains_name", "domains", ["name"], unique=True)

    op.create_table(
        "domain_scores",
        sa.Column("id",              sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("domain_id",       sa.Integer(), sa.ForeignKey("domains.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("pattern_class",   sa.String(16),   nullable=False),
        sa.Column("length",          sa.Integer(),    nullable=False),
        sa.Column("score_pattern",   sa.Float(),      nullable=False, server_default="0"),
        sa.Column("score_length",    sa.Float(),      nullable=False, server_default="0"),
        sa.Column("score_dict",      sa.Float(),      nullable=False, server_default="0"),
        sa.Column("score_cpc",       sa.Float(),      nullable=False, server_default="0"),
        sa.Column("score_pronounce", sa.Float(),      nullable=False, server_default="0"),
        sa.Column("score_catch",     sa.Float(),      nullable=False, server_default="0"),
        sa.Column("score_keep",      sa.Float(),      nullable=False, server_default="0"),
        sa.Column("score_llm",       sa.Float(),      nullable=True),
        sa.Column("llm_notes",       sa.Text(),       nullable=True),
        sa.Column("legal_prh_hit",   sa.Boolean(),    nullable=False, server_default="false"),
        sa.Column("legal_ytj_hit",   sa.Boolean(),    nullable=False, server_default="false"),
        sa.Column("legal_notes",     sa.Text(),       nullable=True),
        sa.Column("scored_at",       sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "lander_content",
        sa.Column("id",               sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("domain_id",        sa.Integer(), sa.ForeignKey("domains.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("mode",             sa.String(16),   nullable=False, server_default="basic"),
        sa.Column("title",            sa.String(200),  nullable=False, server_default=""),
        sa.Column("h1",               sa.String(200),  nullable=False, server_default=""),
        sa.Column("blurb",            sa.Text(),       nullable=False, server_default=""),
        sa.Column("meta_description", sa.String(300),  nullable=False, server_default=""),
        sa.Column("asking_price_eur", sa.Integer(),    nullable=True),
        sa.Column("plugins_json",     sa.Text(),       nullable=True),
        sa.Column("generated_at",     sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at",       sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "leads",
        sa.Column("id",          sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("domain_id",   sa.Integer(), sa.ForeignKey("domains.id", ondelete="SET NULL"), nullable=True),
        sa.Column("domain_name", sa.String(253), nullable=False),
        sa.Column("name",        sa.String(200), nullable=False),
        sa.Column("email",       sa.String(254), nullable=False),
        sa.Column("message",     sa.Text(),      nullable=False),
        sa.Column("status",      sa.String(16),  nullable=False, server_default="new"),
        sa.Column("note",        sa.Text(),      nullable=True),
        sa.Column("created_at",  sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at",  sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_leads_domain_name", "leads", ["domain_name"])

    op.create_table(
        "signals",
        sa.Column("id",           sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("domain_name",  sa.String(253), nullable=False),
        sa.Column("signal_type",  sa.String(32),  nullable=False),
        sa.Column("source",       sa.String(64),  nullable=False, server_default="manual"),
        sa.Column("payload_json", sa.Text(),      nullable=True),
        sa.Column("signal_date",  sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_signals_domain_name", "signals", ["domain_name"])

    op.create_table(
        "tasks",
        sa.Column("id",           sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("task_type",    sa.String(64),  nullable=False),
        sa.Column("domain_name",  sa.String(253), nullable=True),
        sa.Column("payload_json", sa.Text(),      nullable=True),
        sa.Column("status",       sa.String(16),  nullable=False, server_default="pending"),
        sa.Column("retries",      sa.Integer(),   nullable=False, server_default="0"),
        sa.Column("error_msg",    sa.Text(),      nullable=True),
        sa.Column("created_at",   sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at",   sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_tasks_status",      "tasks", ["status"])
    op.create_index("ix_tasks_domain_name", "tasks", ["domain_name"])
    op.create_index("ix_tasks_task_type",   "tasks", ["task_type"])

    op.create_table(
        "events",
        sa.Column("id",           sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("event_type",   sa.String(64),   nullable=False),
        sa.Column("domain_id",    sa.Integer(),    sa.ForeignKey("domains.id", ondelete="SET NULL"), nullable=True),
        sa.Column("domain_name",  sa.String(253),  nullable=True),
        sa.Column("payload_json", sa.Text(),       nullable=True),
        sa.Column("created_at",   sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_events_event_type",  "events", ["event_type"])
    op.create_index("ix_events_domain_name", "events", ["domain_name"])
    op.create_index("ix_events_created_at",  "events", ["created_at"])

    op.create_table(
        "kanban_cards",
        sa.Column("id",         sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("text",       sa.Text(),       nullable=False),
        sa.Column("column",     sa.String(16),   nullable=False, server_default="todo"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("archived",   sa.Boolean(),    nullable=False, server_default="false"),
    )


def downgrade() -> None:
    op.drop_table("kanban_cards")
    op.drop_table("events")
    op.drop_table("tasks")
    op.drop_table("signals")
    op.drop_table("leads")
    op.drop_table("lander_content")
    op.drop_table("domain_scores")
    op.drop_table("domains")
