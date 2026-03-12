"""
Job: droplist_ingest
Systemd timer: daily

Fetches the next 30 days of expiring .fi domains from the Traficom OData API,
evaluates each one with the deterministic scorer, upserts Domain + DomainScore
records (lifecycle_state=candidate), and publishes today's and tomorrow's top
drops to Telegram.

The OData API is public — no EPP cert required.
"""
from __future__ import annotations

import calendar
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Optional


def _add_one_month(dt: datetime) -> datetime:
    """Add exactly one calendar month (handles month-end edge cases)."""
    month = dt.month + 1
    year = dt.year + (month - 1) // 12
    month = ((month - 1) % 12) + 1
    max_day = calendar.monthrange(year, month)[1]
    return dt.replace(year=year, month=month, day=min(dt.day, max_day))

from sqlalchemy import delete, select

from src.app.db import get_session
from src.app.events import emit
from src.app.models import Domain, DomainScore
from src.app.settings import settings
from src.connectors.traficoms import TraficomError, fetch_odata_drops
from src.eval.deterministic import evaluate

logger = logging.getLogger(__name__)

def run(window_days: int = 30) -> None:
    with get_session() as session:
        emit(session, "droplist_ingest_started", payload={"window_days": window_days})

    logger.info("droplist_ingest: fetching %d-day window", window_days)

    try:
        records = fetch_odata_drops(window_days)
    except (TraficomError, Exception) as exc:
        with get_session() as session:
            emit(session, "droplist_ingest_fail", payload={"error": str(exc)})
        logger.error("droplist_ingest fetch failed: %s", exc)
        return

    if not records:
        logger.info("droplist_ingest: empty result")
        with get_session() as session:
            emit(session, "droplist_ingest_ok", payload={"count": 0})
        return

    logger.info("droplist_ingest: evaluating %d domains", len(records))
    saved = 0

    for rec in records:
        domain_name = rec.name + ".fi"
        drop_at = _add_one_month(rec.drop_at)
        r = evaluate(rec.name)

        # Holder note stored in domain notes only when the domain row is new
        holder_note: Optional[str] = None
        if rec.holder:
            holder_note = f"holder: {rec.holder}"
            if rec.org_id:
                holder_note += f" ({rec.org_id})"

        try:
            with get_session() as session:
                # Get or create Domain row
                existing = session.scalar(
                    select(Domain).where(Domain.name == domain_name)
                )
                if existing:
                    d = existing
                    # Only update drop_date and registry status for candidates
                    if d.lifecycle_state == "candidate":
                        d.drop_date = drop_at
                        d.registry_status = rec.state
                else:
                    d = Domain(
                        name=domain_name,
                        lifecycle_state="candidate",
                        drop_date=drop_at,
                        registry_status=rec.state,
                        notes=holder_note,
                    )
                    session.add(d)
                    session.flush()

                # Upsert DomainScore
                existing_score = session.scalar(
                    select(DomainScore).where(DomainScore.domain_id == d.id)
                )
                sc = existing_score or DomainScore(domain_id=d.id)
                if not existing_score:
                    session.add(sc)

                sc.pattern_class    = r.pattern_class
                sc.length           = r.length
                sc.score_pattern    = r.score_pattern
                sc.score_length     = r.score_length
                sc.score_dict       = r.score_dict
                sc.score_cpc        = r.score_cpc
                sc.score_pronounce  = r.score_pronounce
                sc.score_catch      = r.score_catch
                sc.score_keep       = r.score_keep
                sc.scored_at        = datetime.now(timezone.utc)

                if r.auto_super and not d.super_premium:
                    d.super_premium = True

            saved += 1
        except Exception as exc:
            logger.warning("droplist_ingest: failed to save %s: %s", domain_name, exc)

    logger.info("droplist_ingest: saved %d/%d", saved, len(records))

    # Prune stale candidates whose drop date has passed
    with get_session() as session:
        result = session.execute(
            delete(Domain)
            .where(Domain.lifecycle_state == "candidate")
            .where(Domain.drop_date < datetime.now(timezone.utc))
        )
        if result.rowcount:
            logger.info("droplist_ingest: pruned %d stale past candidates", result.rowcount)

    today = date.today()
    _publish_telegram(today)
    _publish_telegram(today + timedelta(days=1))

    with get_session() as session:
        emit(session, "droplist_ingest_ok", payload={
            "total": len(records), "saved": saved,
        })


def _publish_telegram(drop_date: date) -> None:
    try:
        from src.connectors.telegram_bot import send_message
    except ImportError:
        return

    try:
        with get_session() as session:
            rows = session.execute(
                select(Domain, DomainScore)
                .join(DomainScore, DomainScore.domain_id == Domain.id, isouter=True)
                .where(Domain.lifecycle_state == "candidate")
                .where(Domain.drop_date >= datetime.combine(drop_date, datetime.min.time()).replace(tzinfo=timezone.utc))
                .where(Domain.drop_date <  datetime.combine(drop_date + timedelta(days=1), datetime.min.time()).replace(tzinfo=timezone.utc))
                .order_by(DomainScore.score_catch.desc().nullslast())
                .limit(settings.droplist_top_n)
            ).all()
    except Exception as exc:
        logger.warning("droplist_ingest: Telegram query failed: %s", exc)
        return

    if not rows:
        return

    lines = []
    for domain, score in rows:
        sld   = domain.name.removesuffix(".fi")
        time_s = domain.drop_date.strftime("%H:%M") if domain.drop_date else "?"
        catch = f"{score.score_catch:.0f}" if score else "?"
        cls   = f"[{score.pattern_class}]" if score else ""
        sp    = "⭐" if domain.super_premium else ""
        lines.append(f"{sp}<code>{sld}</code> {cls} {catch} {time_s}")

    text = (
        f"<b>🗓 Drops {drop_date} — Top {len(rows)}</b>\n\n"
        + "\n".join(lines)
    )
    try:
        send_message(text)
    except Exception as exc:
        logger.warning("droplist_ingest: Telegram send failed: %s", exc)


def main() -> None:
    import argparse
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
    )
    p = argparse.ArgumentParser()
    p.add_argument("--window", type=int, default=40,
                   help="Days ahead to fetch (default 40 = full next month)")
    args = p.parse_args()
    run(args.window)


if __name__ == "__main__":
    main()
