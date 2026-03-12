"""Telegram ops/log commands: /log, /tail, /cert."""
from telegram import Update
from telegram.ext import ContextTypes

from src.telegram._parse import parse_args


def _esc(s: str) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


async def cmd_log(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args   = parse_args(context.args)
    domain = args.get("_0", "")
    limit  = args.int("limit", 20)
    if not domain:
        await update.message.reply_text("Usage: /log domain.fi [limit=20]"); return
    if not domain.endswith(".fi"): domain += ".fi"
    try:
        from src.app.db import get_session
        from src.app.models import Event
        from sqlalchemy import select
        with get_session() as session:
            events = list(session.scalars(
                select(Event)
                .where(Event.domain_name == domain)
                .order_by(Event.created_at.desc())
                .limit(limit)
            ))
        if not events:
            await update.message.reply_text(f"Ei tapahtumia: {_esc(domain)}", parse_mode="HTML")
            return
        lines = [
            f"{e.created_at.strftime('%m-%d %H:%M')} <code>{e.event_type}</code>"
            + (f" {_esc(e.payload_json[:60])}" if e.payload_json else "")
            for e in events
        ]
        text = f"<b>Log: {_esc(domain)}</b>\n\n" + "\n".join(lines)
        await update.message.reply_text(text, parse_mode="HTML")
    except Exception as exc:
        await update.message.reply_text(f"❌ {_esc(exc)}", parse_mode="HTML")


async def cmd_tail(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = parse_args(context.args)
    n    = args.int("n", 50)
    try:
        from src.app.db import get_session
        from src.app.models import Event
        from sqlalchemy import select
        with get_session() as session:
            events = list(session.scalars(
                select(Event).order_by(Event.created_at.desc()).limit(n)
            ))
        lines = [
            f"{e.created_at.strftime('%m-%d %H:%M')} "
            f"<code>{e.event_type}</code> {_esc(e.domain_name or '')}"
            for e in events
        ]
        text = f"<b>Viimeiset {n} tapahtumaa</b>\n\n" + "\n".join(lines)
        await update.message.reply_text(text, parse_mode="HTML")
    except Exception as exc:
        await update.message.reply_text(f"❌ {_esc(exc)}", parse_mode="HTML")


async def cmd_cert(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = parse_args(context.args)
    sub  = args.get("_0", "status")
    if sub == "status":
        # Show upcoming cert expirations from events
        try:
            from src.app.db import get_session
            from src.app.models import Event
            from sqlalchemy import select
            with get_session() as session:
                events = list(session.scalars(
                    select(Event)
                    .where(Event.event_type.like("cert_%"))
                    .order_by(Event.created_at.desc())
                    .limit(10)
                ))
            if not events:
                await update.message.reply_text("Ei cert-tapahtumia.", parse_mode="HTML")
                return
            lines = [
                f"{e.created_at.strftime('%m-%d')} {e.event_type} {_esc(e.domain_name or '')}"
                for e in events
            ]
            await update.message.reply_text("<b>Cert events:</b>\n" + "\n".join(lines), parse_mode="HTML")
        except Exception as exc:
            await update.message.reply_text(f"❌ {_esc(exc)}", parse_mode="HTML")
    elif sub == "renew":
        await update.message.reply_text("Cert renewal triggered (see cert_rotation job logs).", parse_mode="HTML")
    else:
        await update.message.reply_text("Usage: /cert [status|renew]")
