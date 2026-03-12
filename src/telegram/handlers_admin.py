"""Telegram /help and /status handlers."""
from telegram import Update
from telegram.ext import ContextTypes

HELP_TEXT = """<b>dotfi</b>

<b>DOMAINS</b>
/whois domain.fi
/register domain.fi [years=1] [mode=basic|rich]
/catch domain.fi [max=EUR] [note="..."]
/inventory [filter=new|core|probation|prune|super] [page=1]
/search text [page=1]
/show domain.fi
/price domain.fi EUR
/tag domain.fi tag1,tag2
/super domain.fi [on|off]
/prune domain.fi [on|off]

<b>DROPS</b>
/drops [date=YYYY-MM-DD] [top|all]
/tomorrow [top|all]
/dayafter [top|all]

<b>LEGAL</b>
/ytj query
/prh query

<b>LEADS</b>
/leads [domain.fi] [limit=10]
/lead ID [status=new|replied|won|lost] [note="..."]

<b>LOGS &amp; OPS</b>
/log domain.fi [limit=20]
/tail [api|worker] [n=50]
/cert [status|renew]

<b>KANBAN</b>
/kanban
/card text...
/doing ID
/done ID

<b>EXAMPLES</b>
<code>/whois kasinot.fi</code>
<code>/register moi.fi years=1 mode=basic</code>
<code>/catch lennot.fi max=200 note="category killer"</code>
<code>/drops date=2026-03-01 top</code>
<code>/price moi.fi 15000</code>
<code>/super moi.fi on</code>
<code>/log moi.fi</code>
<code>/card Fix Cloudflare template drift</code>"""


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(HELP_TEXT, parse_mode="HTML")


async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    from src.app.db import get_session
    from src.app.models import Domain, Event, Task
    from sqlalchemy import func, select
    try:
        with get_session() as session:
            total   = session.scalar(select(func.count()).select_from(Domain).where(Domain.lifecycle_state != "candidate")) or 0
            pending = session.scalar(select(func.count()).select_from(Task).where(Task.status == "pending")) or 0
            last_ev = session.scalar(select(Event).order_by(Event.created_at.desc()))
        last = last_ev.created_at.strftime("%Y-%m-%d %H:%M") if last_ev else "—"
        text = (
            f"<b>dotfi — status</b>\n"
            f"Inventory:       {total} domains\n"
            f"Pending tasks:   {pending}\n"
            f"Last event:      {last}"
        )
    except Exception as exc:
        text = f"<b>Status error:</b> {exc}"
    await update.message.reply_text(text, parse_mode="HTML")
