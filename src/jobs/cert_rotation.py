"""
Job: cert_rotation
Systemd timer: monthly (1st of month, 08:00)

Checks the expiry of the Traficom mTLS client certificate and alerts via
Telegram if renewal is needed.

Traficom requires a valid client certificate for EPP access:
  - Generate new cert well before expiry (RSA-2048 or better, or EC)
  - Upload to Traficom registrar portal
  - Test: openssl s_client -connect epp.domain.fi:700 -cert cert.pem -key key.pem
  - Update TRAFICOM_CERT_PATH + TRAFICOM_KEY_PATH in .env on server
  - Restart services

This job reads TRAFICOM_CERT_PATH from env (or settings) and inspects the cert.
If the cert path is not set, it emits a reminder instead.
"""
from __future__ import annotations
import logging
import os
import subprocess
from datetime import datetime, timezone

from src.app.db import get_session
from src.app.events import emit

logger = logging.getLogger(__name__)

WARN_DAYS_CRITICAL = 14
WARN_DAYS_ALERT    = 45


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _cert_expiry_openssl(cert_path: str) -> datetime | None:
    """
    Parse cert expiry using openssl CLI.
    Returns expiry datetime (UTC) or None on failure.
    """
    try:
        result = subprocess.run(
            ["openssl", "x509", "-noout", "-enddate", "-in", cert_path],
            capture_output=True, text=True, timeout=10,
        )
        if result.returncode != 0:
            logger.warning("openssl x509 failed: %s", result.stderr)
            return None
        # Output: "notAfter=May 12 12:00:00 2026 GMT"
        line = result.stdout.strip()
        date_str = line.split("=", 1)[1]
        return datetime.strptime(date_str, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
    except Exception as exc:
        logger.warning("cert_expiry check failed: %s", exc)
        return None


def run() -> None:
    with get_session() as session:
        emit(session, "cert_rotation_started")

    cert_path = os.getenv("TRAFICOM_CERT_PATH", "")

    if not cert_path:
        _alert_no_cert_configured()
        with get_session() as session:
            emit(session, "cert_rotation_ok", payload={"status": "no_cert_configured"})
        return

    if not os.path.exists(cert_path):
        msg = f"Traficom cert file not found: {cert_path}"
        logger.error(msg)
        with get_session() as session:
            emit(session, "cert_rotation_fail", payload={"error": msg})
        _send_telegram(f"❌ <b>Cert check failed</b>\nFile not found: <code>{cert_path}</code>")
        return

    expiry = _cert_expiry_openssl(cert_path)
    if expiry is None:
        msg = f"Could not parse cert expiry from {cert_path}"
        logger.error(msg)
        with get_session() as session:
            emit(session, "cert_rotation_fail", payload={"error": msg})
        return

    now       = _now()
    days_left = (expiry - now).days

    logger.info("cert_rotation: cert expires %s (%d days)", expiry.date(), days_left)

    with get_session() as session:
        emit(session, "cert_rotation_ok", payload={
            "expires_at": str(expiry.date()),
            "days_left":  days_left,
        })

    if days_left <= 0:
        _send_telegram(
            f"🚨 <b>TRAFICOM CERT EXPIRED!</b>\n"
            f"Cert: <code>{cert_path}</code>\n"
            f"Expired: <code>{expiry.date()}</code>\n\n"
            f"EPP registration is DOWN. Generate + upload new cert immediately."
        )
    elif days_left <= WARN_DAYS_CRITICAL:
        _send_telegram(
            f"🔴 <b>Traficom cert expiring in {days_left} days!</b>\n"
            f"Expires: <code>{expiry.date()}</code>\n"
            f"Action: generate new cert and upload to Traficom portal NOW."
        )
    elif days_left <= WARN_DAYS_ALERT:
        _send_telegram(
            f"🟡 <b>Traficom cert renewal reminder</b>\n"
            f"Expires: <code>{expiry.date()}</code> ({days_left} days)\n"
            f"Plan: generate RSA-2048 cert, upload to Traficom portal, update .env"
        )
    else:
        logger.info("cert_rotation: cert OK (%d days remaining)", days_left)


def _alert_no_cert_configured() -> None:
    """Sent when EPP cert path is not configured — first-run reminder."""
    logger.warning("cert_rotation: TRAFICOM_CERT_PATH not configured")
    _send_telegram(
        "ℹ️ <b>Traficom EPP cert not configured</b>\n\n"
        "Set <code>TRAFICOM_CERT_PATH</code> and <code>TRAFICOM_KEY_PATH</code> "
        "in .env once you have obtained your registrar client certificate.\n\n"
        "Steps:\n"
        "1. Generate: <code>openssl req -newkey rsa:2048 -nodes -keyout traficom.key -x509 -days 365 -out traficom.crt</code>\n"
        "2. Upload cert in Traficom registrar portal\n"
        "3. Whitelist server IP in portal\n"
        "4. Set env vars and restart services"
    )


def _send_telegram(text: str) -> None:
    try:
        from src.connectors.telegram_bot import send_message
        send_message(text)
    except Exception as exc:
        logger.warning("Telegram send failed: %s", exc)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    run()


if __name__ == "__main__":
    main()
