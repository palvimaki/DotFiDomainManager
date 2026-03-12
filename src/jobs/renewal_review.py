"""
Job: renewal_review
Systemd timer: weekly (Sunday night)

Reviews domains expiring within the next N days.

Policy: silence = renew
  - Any domain NOT explicitly flagged prune will be renewed automatically.
  - This job does not trigger renewals itself — Traficom renews automatically
    for accredited registrars. The job's role is triage and alerting.

Actions:
  1. Find all managed domains expiring within WARN_DAYS (default 45).
  2. Emit renewal_warning events for each.
  3. Telegram alert for "probation" domains: require explicit prune decision.
  4. Telegram summary for all expiring domains.
  5. Mark domains flagged prune + close to expiry with a final expiry alert.
"""
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from src.app.db import get_session
from src.app.events import emit
from src.app.models import Domain
from src.app.settings import settings

logger = logging.getLogger(__name__)

WARN_DAYS      = 45   # alert window
URGENT_DAYS    = 14   # second alert threshold
PROBATION_DAYS = 60   # probation domains get extra warning lead time


def _now() -> datetime:
    return datetime.now(timezone.utc)


def run() -> None:
    with get_session() as session:
        emit(session, "renewal_review_started")

    window = _now() + timedelta(days=PROBATION_DAYS)  # wide net for probation
    with get_session() as session:
        domains = list(session.scalars(
            select(Domain)
            .where(Domain.expires_at.is_not(None))
            .where(Domain.expires_at <= window)
            .where(Domain.lifecycle_state.not_in(["candidate", "queued"]))
            .order_by(Domain.expires_at)
        ))

    if not domains:
        logger.info("renewal_review: no domains expiring within %d days", PROBATION_DAYS)
        with get_session() as session:
            emit(session, "renewal_review_ok", payload={"expiring": 0})
        return

    now = _now()
    warn_cutoff   = now + timedelta(days=WARN_DAYS)
    urgent_cutoff = now + timedelta(days=URGENT_DAYS)

    renew_list  = []   # will auto-renew (not prune, not probation)
    prune_list  = []   # marked prune — will NOT renew
    triage_list = []   # probation — need decision
    urgent_list = []   # any domain within URGENT_DAYS

    for d in domains:
        exp = d.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        days_left = (exp - now).days

        if days_left <= URGENT_DAYS:
            urgent_list.append((d, days_left))

        with get_session() as session:
            emit(session, "renewal_warning",
                 domain_name=d.name,
                 payload={"expires_at": str(exp.date()), "days_left": days_left,
                          "prune": d.prune, "lifecycle": d.lifecycle_state})

        if d.prune:
            prune_list.append((d, days_left))
        elif d.lifecycle_state == "probation":
            if exp <= warn_cutoff:
                triage_list.append((d, days_left))
        elif exp <= warn_cutoff:
            renew_list.append((d, days_left))

    logger.info(
        "renewal_review: renew=%d triage=%d prune=%d urgent=%d",
        len(renew_list), len(triage_list), len(prune_list), len(urgent_list),
    )

    _send_telegram_report(renew_list, triage_list, prune_list, urgent_list)

    with get_session() as session:
        emit(session, "renewal_review_ok", payload={
            "renew":   len(renew_list),
            "triage":  len(triage_list),
            "prune":   len(prune_list),
            "urgent":  len(urgent_list),
        })


def _send_telegram_report(renew_list, triage_list, prune_list, urgent_list) -> None:
    try:
        from src.connectors.telegram_bot import send_message
        parts = []

        if urgent_list:
            lines = [f"⏰ <b>URGENT (≤{URGENT_DAYS}d)</b>"]
            for d, days in urgent_list:
                mark = "🗑️ PRUNE" if d.prune else ("⚠️ PROBATION" if d.lifecycle_state == "probation" else "✅ RENEW")
                lines.append(f"  <code>{d.name}</code> {days}d → {mark}")
            parts.append("\n".join(lines))

        if triage_list:
            lines = [f"⚠️ <b>Probation — decide:</b> /prune domain.fi or silence=renew"]
            for d, days in triage_list:
                lines.append(f"  <code>{d.name}</code> {days}d [{d.lifecycle_state}]")
            parts.append("\n".join(lines))

        if prune_list:
            lines = ["🗑️ <b>Flagged for prune (will NOT renew):</b>"]
            for d, days in prune_list:
                lines.append(f"  <code>{d.name}</code> {days}d")
            parts.append("\n".join(lines))

        if renew_list:
            lines = [f"🔄 <b>Auto-renew ({len(renew_list)} domains):</b>"]
            # Only list names, cap at 20 to keep message short
            for d, days in renew_list[:20]:
                lines.append(f"  <code>{d.name}</code> {days}d")
            if len(renew_list) > 20:
                lines.append(f"  …and {len(renew_list) - 20} more")
            parts.append("\n".join(lines))

        if not parts:
            return

        text = "🗓 <b>Renewal Review</b>\n\n" + "\n\n".join(parts)
        send_message(text)
    except Exception as exc:
        logger.warning("Telegram renewal report failed: %s", exc)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    run()


if __name__ == "__main__":
    main()
