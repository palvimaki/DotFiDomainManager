"""Telegram leads commands: /leads, /lead."""
from telegram import Update
from telegram.ext import ContextTypes

from src.telegram._parse import parse_args


def _esc(s: str) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


async def cmd_leads(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args   = parse_args(context.args)
    domain = args.get("_0")
    limit  = args.int("limit", 10)
    if domain and not domain.endswith(".fi"): domain += ".fi"
    try:
        from src.app.db import get_session
        from src.services.lead_service import get_leads
        with get_session() as session:
            leads = get_leads(session, domain_name=domain, limit=limit)
        if not leads:
            await update.message.reply_text("Ei liidejä.", parse_mode="HTML"); return
        lines = [
            f"#{l.id} <b>{_esc(l.domain_name)}</b> — {_esc(l.name)} "
            f"[{l.status}] {l.created_at.strftime('%m-%d')}"
            for l in leads
        ]
        text = f"<b>Liidit</b> {('— ' + _esc(domain)) if domain else ''}\n\n" + "\n".join(lines)
        await update.message.reply_text(text, parse_mode="HTML")
    except Exception as exc:
        await update.message.reply_text(f"❌ {_esc(exc)}", parse_mode="HTML")


async def cmd_lead(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args    = parse_args(context.args)
    lead_id = args.int("_0")
    status  = args.get("status")
    note    = args.get("note")
    if not lead_id:
        await update.message.reply_text("Usage: /lead ID [status=new|replied|won|lost] [note=\"...\"]")
        return
    try:
        from src.services.lead_service import update_lead
        lead = update_lead(lead_id, status=status, note=note)
        text = (
            f"<b>Liidi #{lead.id}</b> — {_esc(lead.domain_name)}\n"
            f"Nimi:    {_esc(lead.name)}\n"
            f"Email:   {_esc(lead.email)}\n"
            f"Status:  {lead.status}\n"
            f"Viesti:  {_esc(lead.message[:200])}\n"
            f"Huomio:  {_esc(lead.note or '—')}"
        )
        await update.message.reply_text(text, parse_mode="HTML")
    except Exception as exc:
        await update.message.reply_text(f"❌ {_esc(exc)}", parse_mode="HTML")
