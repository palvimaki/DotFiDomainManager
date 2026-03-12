"""Email connector — SMTP send for lead notifications."""
from __future__ import annotations
import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from src.app.settings import settings

logger = logging.getLogger(__name__)


def send_email(to: str, subject: str, body: str, html: str | None = None) -> None:
    if not settings.smtp_host:
        logger.warning("SMTP not configured; email not sent to %s", to)
        return

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"]    = settings.mail_from
    msg["To"]      = to
    msg.attach(MIMEText(body, "plain", "utf-8"))
    if html:
        msg.attach(MIMEText(html, "html", "utf-8"))

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as s:
        s.ehlo()
        s.starttls()
        s.login(settings.smtp_user, settings.smtp_pass)
        s.sendmail(settings.mail_from, [to], msg.as_string())
    logger.info("Email sent to %s: %s", to, subject)


def notify_lead(domain: str, name: str, email: str, message: str) -> None:
    subject = f"Uusi tarjouspyyntö — {domain}"
    body = (
        f"Uusi tarjouspyyntö verkkotunnukselle {domain}\n\n"
        f"Nimi:       {name}\n"
        f"Sähköposti: {email}\n\n"
        f"Viesti:\n{message}\n"
    )
    html = (
        f"<h2>Uusi tarjouspyyntö — {domain}</h2>"
        f"<p><b>Nimi:</b> {name}<br>"
        f"<b>Sähköposti:</b> <a href='mailto:{email}'>{email}</a></p>"
        f"<p><b>Viesti:</b><br>{message.replace(chr(10), '<br>')}</p>"
    )
    send_email(settings.mail_to, subject, body, html)
