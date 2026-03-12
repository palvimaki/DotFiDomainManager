"""Telegram legal commands: /ytj, /prh."""
from telegram import Update
from telegram.ext import ContextTypes

from src.telegram._parse import parse_args


def _esc(s: str) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


async def cmd_ytj(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = parse_args(context.args)
    query = args.rest(0)
    if not query:
        await update.message.reply_text("Usage: /ytj hakusana")
        return
    try:
        from src.connectors.prh import ytj_search
        results = ytj_search(query, max_results=15)
        if not results:
            await update.message.reply_text(f"YTJ: ei tuloksia haulle '{_esc(query)}'", parse_mode="HTML")
            return
        lines = []
        for r in results:
            status = r.get("status", "")
            flag   = "✅" if status not in ("DISSOLVED","BANKRUPT","DELETED") else "❌"
            lines.append(
                f"{flag} {_esc(r['name'])} "
                f"<code>{r.get('businessId','')}</code> "
                f"{r.get('companyForm','')} [{status}]"
            )
        text = f"<b>YTJ:</b> {_esc(query)} — {len(results)} tulosta\n\n" + "\n".join(lines)
        await update.message.reply_text(text, parse_mode="HTML")
    except Exception as exc:
        await update.message.reply_text(f"❌ {_esc(exc)}", parse_mode="HTML")


async def cmd_prh(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = parse_args(context.args)
    query = args.rest(0)
    if not query:
        await update.message.reply_text("Usage: /prh hakusana")
        return
    try:
        from src.connectors.prh import prh_trademark_search
        results = prh_trademark_search(query)
        if not results:
            await update.message.reply_text(f"PRH TM: ei tuloksia haulle '{_esc(query)}'", parse_mode="HTML")
            return
        lines = []
        for r in results:
            status = r.get("status","")
            flag   = "⚠️" if status == "valid" else "ℹ️"
            cls    = ",".join(str(c) for c in r.get("classes",[]))
            lines.append(
                f"{flag} {_esc(r['trademarkWord'])} — {_esc(r['applicant'])} "
                f"[{status}] kl.{cls}"
            )
        text = f"<b>PRH TM:</b> {_esc(query)} — {len(results)} tulosta\n\n" + "\n".join(lines)
        await update.message.reply_text(text, parse_mode="HTML")
    except Exception as exc:
        await update.message.reply_text(f"❌ {_esc(exc)}", parse_mode="HTML")
