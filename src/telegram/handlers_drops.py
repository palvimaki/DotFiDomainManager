"""Telegram drop-list commands: /drops, /tomorrow, /dayafter."""
import datetime

from telegram import Update
from telegram.ext import ContextTypes

from src.telegram._parse import parse_args


def _esc(s: str) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


async def _send_drops(update: Update, drop_date: datetime.date, top_only: bool) -> None:
    from src.app.db import get_session
    from src.app.models import Domain, DomainScore
    from sqlalchemy import select
    from datetime import timezone

    day_start = datetime.datetime.combine(drop_date, datetime.time.min).replace(tzinfo=timezone.utc)
    day_end   = day_start + datetime.timedelta(days=1)

    try:
        with get_session() as session:
            q = (
                select(Domain, DomainScore)
                .join(DomainScore, DomainScore.domain_id == Domain.id, isouter=True)
                .where(Domain.lifecycle_state == "candidate")
                .where(Domain.drop_date >= day_start)
                .where(Domain.drop_date <  day_end)
                .order_by(Domain.drop_date.asc())
            )
            if top_only:
                q = q.limit(40)
            rows = session.execute(q).all()

        if not rows:
            await update.message.reply_text(
                f"Ei droplist-tietoja päivälle {drop_date}. "
                f"Tarkista että droplist_ingest on ajossa.",
                parse_mode="HTML",
            )
            return

        top_label = "Top 40" if top_only else "Kaikki"
        lines = []
        for domain, score in rows:
            sld    = domain.name.removesuffix(".fi")
            time_s = domain.drop_date.strftime("%H:%M") if domain.drop_date else "?"
            catch  = f"{score.score_catch:.0f}" if score else "?"
            cls    = f"[{score.pattern_class}]" if score else ""
            sp     = "⭐" if domain.super_premium else ""
            prh    = " ®" if (score and score.legal_prh_hit) else ""
            lines.append(f"{time_s} {sp}<code>{sld}</code> {cls} {catch}{prh}")

        header = f"<b>Drops {drop_date}</b> — {top_label} ({len(rows)} kpl)\n\n"
        # Split into chunks under Telegram's 4096-char limit
        chunks = []
        current = header
        for line in lines:
            if len(current) + len(line) + 1 > 4000:
                chunks.append(current)
                current = line
            else:
                current += line + "\n"
        if current:
            chunks.append(current)
        for chunk in chunks:
            await update.message.reply_text(chunk, parse_mode="HTML")

    except Exception as exc:
        await update.message.reply_text(f"❌ {_esc(exc)}", parse_mode="HTML")


async def cmd_drops(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args   = parse_args(context.args)
    date_s = args.get("date") or args.get("_0")
    top    = "all" not in (context.args or [])

    if date_s:
        try:
            drop_date = datetime.date.fromisoformat(date_s[:10])
        except ValueError:
            await update.message.reply_text("Päivämäärämuoto: YYYY-MM-DD")
            return
    else:
        drop_date = datetime.date.today()

    await _send_drops(update, drop_date, top)


async def cmd_today(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    top = "all" not in (context.args or [])
    await _send_drops(update, datetime.date.today(), top)


async def cmd_tomorrow(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    top = "all" not in (context.args or [])
    await _send_drops(update, datetime.date.today() + datetime.timedelta(days=1), top)


async def cmd_dayafter(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    top = "all" not in (context.args or [])
    await _send_drops(update, datetime.date.today() + datetime.timedelta(days=2), top)


async def cmd_drops_week(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show count of candidates for each day this week."""
    from src.app.db import get_session
    from src.app.models import Domain
    from sqlalchemy import select, func
    from datetime import timezone

    today = datetime.date.today()
    lines = [f"<b>Drop calendar — next 7 days</b>\n"]
    try:
        with get_session() as session:
            for i in range(7):
                d = today + datetime.timedelta(days=i)
                day_start = datetime.datetime.combine(d, datetime.time.min).replace(tzinfo=timezone.utc)
                day_end   = day_start + datetime.timedelta(days=1)
                count = session.scalar(
                    select(func.count()).select_from(Domain)
                    .where(Domain.lifecycle_state == "candidate")
                    .where(Domain.drop_date >= day_start)
                    .where(Domain.drop_date <  day_end)
                )
                lines.append(f"{d}  {count or 0} domains")
        await update.message.reply_text("\n".join(lines), parse_mode="HTML")
    except Exception as exc:
        await update.message.reply_text(f"❌ {_esc(exc)}", parse_mode="HTML")
