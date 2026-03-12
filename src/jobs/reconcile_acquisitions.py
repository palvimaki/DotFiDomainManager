"""
Job: reconcile_acquisitions
Systemd timer: every 10 minutes (frequent) to catch and retry tasks.

Processes pending tasks from the tasks table:
  create_cf_zone        → ensure_zone(), update domain.cf_zone_id
  apply_dns_template    → apply_dns_template(), emit dns_applied
  generate_lander       → generate_content(), advance lifecycle to lander_ready
  catch_requested       → (interface with dropcatch provider — log and alert if stale)

Idempotent: re-running is safe.
"""
import json
import logging
from datetime import datetime, timezone

from sqlalchemy import select

from src.app.db import get_session
from src.app.events import emit
from src.app.models import Domain, Task

logger = logging.getLogger(__name__)

MAX_RETRIES = 5


def _now() -> datetime:
    return datetime.now(timezone.utc)


def run() -> None:
    with get_session() as session:
        emit(session, "reconcile_acquisitions_started")

    processed = ok = failed = 0
    with get_session() as session:
        pending_tasks = list(session.scalars(
            select(Task)
            .where(Task.status == "pending")
            .where(Task.retries < MAX_RETRIES)
            .order_by(Task.created_at)
            .limit(50)
        ))

    for task in pending_tasks:
        processed += 1
        try:
            _run_task(task)
            ok += 1
        except Exception as exc:
            logger.warning("Task %s failed: %s", task.id, exc)
            failed += 1

    logger.info("reconcile_acquisitions: processed=%d ok=%d failed=%d", processed, ok, failed)
    with get_session() as session:
        emit(session, "reconcile_acquisitions_ok",
             payload={"processed": processed, "ok": ok, "failed": failed})


def _run_task(task: Task) -> None:
    domain_name = task.domain_name
    payload = json.loads(task.payload_json) if task.payload_json else {}

    # Mark running
    with get_session() as session:
        t = session.get(Task, task.id)
        if not t or t.status not in ("pending",):
            return  # already handled
        t.status     = "running"
        t.updated_at = _now()

    try:
        if task.task_type == "create_cf_zone":
            _create_cf_zone(domain_name)
        elif task.task_type == "apply_dns_template":
            _apply_dns_template(domain_name)
        elif task.task_type == "generate_lander":
            _generate_lander(domain_name)
        elif task.task_type == "sedo_list":
            _sedo_list(domain_name)
        elif task.task_type == "catch_requested":
            _check_catch_staleness(task, domain_name, payload)
        else:
            logger.warning("Unknown task type: %s", task.task_type)
            _mark_task(task.id, "done")
            return

        _mark_task(task.id, "done")

    except Exception as exc:
        with get_session() as session:
            t = session.get(Task, task.id)
            if t:
                t.status     = "failed" if t.retries + 1 >= MAX_RETRIES else "pending"
                t.retries    = t.retries + 1
                t.error_msg  = str(exc)
                t.updated_at = _now()
        raise


def _mark_task(task_id: int, status: str) -> None:
    with get_session() as session:
        t = session.get(Task, task_id)
        if t:
            t.status     = status
            t.updated_at = _now()


def _create_cf_zone(domain_name: str) -> None:
    from src.connectors.cloudflare import ensure_zone
    result = ensure_zone(domain_name)
    with get_session() as session:
        d = session.scalar(select(Domain).where(Domain.name == domain_name))
        if d:
            d.cf_zone_id = result["zone_id"]
            d.updated_at = _now()
            if d.lifecycle_state == "acquired":
                d.lifecycle_state = "provisioned"
        emit(session, "zone_created",
             domain_name=domain_name,
             payload={
                 "zone_id":        result["zone_id"],
                 "name_servers":   result["name_servers"],
                 "already_existed": result["already_existed"],
             })
    logger.info("CF zone ok for %s: %s", domain_name, result["zone_id"])


def _apply_dns_template(domain_name: str) -> None:
    from src.connectors.cloudflare import apply_dns_template
    with get_session() as session:
        d = session.scalar(select(Domain).where(Domain.name == domain_name))
        zone_id = d.cf_zone_id if d else None

    if not zone_id:
        # Zone not yet created — re-queue dns after zone
        raise RuntimeError(f"No CF zone yet for {domain_name}, will retry")

    result = apply_dns_template(zone_id)
    with get_session() as session:
        emit(session, "dns_applied",
             domain_name=domain_name,
             payload={"zone_id": zone_id, "records": result})
    logger.info("DNS template applied for %s", domain_name)


def _generate_lander(domain_name: str) -> None:
    from src.services.lander_service import generate_content
    generate_content(domain_name)
    logger.info("Lander generated for %s", domain_name)


def _sedo_list(domain_name: str) -> None:
    """List a newly acquired domain on Sedo at the default price."""
    from src.app.settings import settings
    if not settings.sedo_partner_id:
        logger.info("Sedo not configured, skipping listing for %s", domain_name)
        return

    from src.connectors.marketplace_sedo import SedoError, add_domain
    from src.app.db import get_session as _gs

    # Use asking_price_eur if already set on the domain, else default
    with _gs() as session:
        d = session.scalar(select(Domain).where(Domain.name == domain_name))
        price = float(d.asking_price_eur) if d and d.asking_price_eur else None

    try:
        add_domain(domain_name, price=price)
        with get_session() as session:
            emit(session, "sedo_listed",
                 domain_name=domain_name,
                 payload={"price": price or settings.sedo_default_price_eur})
        logger.info("Sedo listing created for %s", domain_name)
    except SedoError as exc:
        # Non-fatal — domain is caught successfully, Sedo is just a listing
        logger.warning("Sedo listing failed for %s: %s", domain_name, exc)
        with get_session() as session:
            emit(session, "sedo_list_failed",
                 domain_name=domain_name,
                 payload={"error": str(exc)})
        # Don't raise — don't let Sedo failure block the rest of the pipeline


def _check_catch_staleness(task: Task, domain_name: str, payload: dict) -> None:
    """Alert via Telegram if a catch request is more than 7 days old and still pending."""
    from datetime import timedelta
    age = _now() - task.created_at.replace(tzinfo=timezone.utc)
    if age.days > 7:
        try:
            from src.connectors.telegram_bot import send_message
            send_message(
                f"⚠️ Catch request for <b>{domain_name}</b> is {age.days} days old "
                f"and still pending. Check with your dropcatch provider."
            )
        except Exception:
            pass
    # Mark done — it's informational only
    _mark_task(task.id, "done")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    run()


if __name__ == "__main__":
    main()
