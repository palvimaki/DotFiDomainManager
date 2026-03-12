"""
Job: cloudflare_audit
Systemd timer: nightly

Audits all provisioned domains for DNS template drift.
Emits cf_audit_drift events for drifted zones and can auto-fix.
"""
import logging
from datetime import datetime, timezone

from sqlalchemy import select

from src.app.db import get_session
from src.app.events import emit
from src.app.models import Domain

logger = logging.getLogger(__name__)
AUTO_FIX = True  # re-apply template when drift found


def run() -> None:
    with get_session() as session:
        emit(session, "cloudflare_audit_started")

    with get_session() as session:
        domains = list(session.scalars(
            select(Domain)
            .where(Domain.cf_zone_id.is_not(None))
            .where(Domain.lifecycle_state.in_(["provisioned", "lander_ready", "core", "probation"]))
        ))

    logger.info("cf_audit: checking %d zones", len(domains))
    ok_count = drift_count = error_count = 0

    for domain in domains:
        try:
            from src.connectors.cloudflare import audit_template, apply_dns_template
            report = audit_template(domain.cf_zone_id)
            if report["ok"]:
                ok_count += 1
            else:
                drift_count += 1
                logger.warning("CF drift on %s: %s", domain.name, report["drift"])
                with get_session() as session:
                    emit(session, "cf_audit_drift",
                         domain_name=domain.name,
                         payload={"zone_id": domain.cf_zone_id, "drift": report["drift"]})
                if AUTO_FIX:
                    apply_dns_template(domain.cf_zone_id)
                    with get_session() as session:
                        emit(session, "cf_audit_fixed", domain_name=domain.name,
                             payload={"zone_id": domain.cf_zone_id})
                    logger.info("CF drift auto-fixed for %s", domain.name)
        except Exception as exc:
            error_count += 1
            logger.error("cf_audit error for %s: %s", domain.name, exc)
            with get_session() as session:
                emit(session, "cf_audit_error",
                     domain_name=domain.name,
                     payload={"error": str(exc)})

    logger.info("cf_audit done: ok=%d drift=%d errors=%d", ok_count, drift_count, error_count)
    with get_session() as session:
        emit(session, "cloudflare_audit_ok",
             payload={"ok": ok_count, "drift": drift_count, "errors": error_count})

    if drift_count or error_count:
        try:
            from src.connectors.telegram_bot import send_message
            send_message(
                f"🔍 CF Audit: {ok_count} ok · {drift_count} drift (auto-fixed) · {error_count} errors"
            )
        except Exception:
            pass


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    run()


if __name__ == "__main__":
    main()
