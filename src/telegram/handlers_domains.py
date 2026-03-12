"""Telegram domain command handlers. All logic delegated to services."""
import math

from telegram import Update
from telegram.ext import ContextTypes

from src.telegram._parse import parse_args


def _esc(s: str) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


async def cmd_whois(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = parse_args(context.args)
    domain = args.get("_0", "")
    if not domain:
        await update.message.reply_text("Usage: /whois domain.fi")
        return
    if not domain.endswith(".fi"):
        domain += ".fi"
    try:
        from src.connectors.whois_rdap import check_domain
        info = check_domain(domain)
    except Exception as exc:
        await update.message.reply_text(f"❌ {_esc(exc)}")
        return

    if info.get("available"):
        sld = domain.removesuffix(".fi")
        from src.eval.deterministic import evaluate
        r = evaluate(sld)
        drop = info.get("drop_date")
        drop_line = f"Vapautuu:  {drop}\n" if drop else ""
        text = (
            f"✅ <b>{_esc(domain)}</b> — VAPAA\n"
            f"{drop_line}"
            f"Catch: {r.score_catch:.0f}  Keep: {r.score_keep:.0f}  [{r.pattern_class}]\n\n"
            f"<code>/register {domain}</code>\n"
            f"<code>/catch {domain}</code>"
        )
    else:
        ns     = ", ".join(info.get("nameservers") or []) or "—"
        status = ", ".join(info.get("status") or []) or "—"
        reg    = (info.get("registered") or "—")[:10]
        exp    = (info.get("expires")    or "—")[:10]
        text = (
            f"🔒 <b>{_esc(domain)}</b> — VARATTU\n"
            f"Omistaja:  {_esc(str(info.get('registrant') or '—'))}\n"
            f"Rekist.:   {reg}\n"
            f"Vanhenee:  {exp}\n"
            f"Status:    {_esc(status)}\n"
            f"Registrar: {_esc(str(info.get('registrar') or '—'))}\n"
            f"NS:        {_esc(ns)}"
        )
    await update.message.reply_text(text, parse_mode="HTML")


def _get_provider():
    """Lazy-load the configured catch/register provider."""
    from src.connectors.catch_provider_example import ScriptCatchProvider
    return ScriptCatchProvider()


async def cmd_register(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args    = parse_args(context.args)
    domain  = args.get("_0", "")
    account = args.get("_1", "default")
    if not domain:
        await update.message.reply_text("Usage: /register domain.fi [account]")
        return
    sld = domain.removesuffix(".fi")
    try:
        await update.message.reply_text(
            f"🛒 <b>register launched</b>\n"
            f"Domain:  <code>{sld}.fi</code>\n"
            f"Account: <code>{account}</code>",
            parse_mode="HTML"
        )
        provider = _get_provider()
        result = await provider.register(sld, account=account)
        if not result.success:
            await update.message.reply_text(f"❌ {_esc(result.message)}", parse_mode="HTML")
    except Exception as exc:
        await update.message.reply_text(f"❌ {_esc(exc)}", parse_mode="HTML")


async def cmd_catch(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args    = parse_args(context.args)
    domain  = args.get("_0", "")
    account = args.get("_1", "default")
    if not domain:
        await update.message.reply_text("Usage: /catch domain.fi [account]")
        return
    sld = domain.removesuffix(".fi")

    try:
        await update.message.reply_text(
            f"🎯 <b>catch launched</b>\n"
            f"Domain:  <code>{sld}.fi</code>\n"
            f"Account: <code>{account}</code>",
            parse_mode="HTML"
        )
        provider = _get_provider()
        result = await provider.catch(sld, account=account)
        if not result.success:
            await update.message.reply_text(f"❌ {_esc(result.message)}", parse_mode="HTML")
    except Exception as exc:
        await update.message.reply_text(f"❌ {_esc(exc)}", parse_mode="HTML")


async def cmd_inventory(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args    = parse_args(context.args)
    filter_ = args.get("filter") or (args.get("_0") if args.get("_0") and not args.get("_0","").isdigit() else None)
    page    = args.int("page", 1)
    size    = args.int("size", 25)
    try:
        from src.app.db import get_session
        from src.services.domain_service import inventory
        with get_session() as session:
            domains, total = inventory(session, filter_state=filter_, page=page, size=size)
        pages = max(1, math.ceil(total / size))
        lines = []
        for d in domains:
            fl = ("⭐" if d.super_premium else "") + ("🗑" if d.prune else "")
            pr = f" {d.asking_price_eur}€" if d.asking_price_eur else ""
            lines.append(f"{fl}<code>{d.name}</code> [{d.lifecycle_state[:5]}]{pr}")
        header = f"<b>Inventory</b> [{filter_ or 'all'}] — {total} | s.{page}/{pages}\n\n"
        text   = header + "\n".join(lines) if lines else header + "Tyhjä."
        await update.message.reply_text(text, parse_mode="HTML")
    except Exception as exc:
        await update.message.reply_text(f"❌ {_esc(exc)}", parse_mode="HTML")


async def cmd_search(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = parse_args(context.args)
    q    = args.rest(0)
    if not q:
        await update.message.reply_text("Usage: /search teksti")
        return
    page = args.int("page", 1)
    size = args.int("size", 10)
    try:
        from src.app.db import get_session
        from src.services.domain_service import search
        with get_session() as session:
            domains, total = search(session, q, page=page, size=size)
        pages = max(1, math.ceil(total / size))
        lines = [f"<code>{d.name}</code> [{d.lifecycle_state}]" for d in domains]
        text  = f"<b>Haku:</b> {_esc(q)} — {total} | s.{page}/{pages}\n\n" + ("\n".join(lines) or "Ei tuloksia.")
        await update.message.reply_text(text, parse_mode="HTML")
    except Exception as exc:
        await update.message.reply_text(f"❌ {_esc(exc)}", parse_mode="HTML")


async def cmd_show(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = parse_args(context.args)
    domain = args.get("_0", "")
    if not domain:
        await update.message.reply_text("Usage: /show domain.fi")
        return
    if not domain.endswith(".fi"):
        domain += ".fi"
    try:
        from src.app.db import get_session
        from src.app.models import Domain, Event
        from sqlalchemy import select
        with get_session() as session:
            d = session.scalar(select(Domain).where(Domain.name == domain))
            if not d:
                await update.message.reply_text(f"Ei löydy: {domain}")
                return
            sc = d.score
            evs = list(session.scalars(
                select(Event).where(Event.domain_name == domain)
                             .order_by(Event.created_at.desc()).limit(5)
            ))
        fl = ("⭐ " if d.super_premium else "") + ("🗑 " if d.prune else "")
        score_line = ""
        if sc:
            score_line = f"Score: catch={sc.score_catch:.0f} keep={sc.score_keep:.0f} [{sc.pattern_class}]\n"
            if sc.score_llm is not None:
                score_line += f"LLM:   {sc.score_llm:.0f} — {_esc(sc.llm_notes or '')}\n"
            if sc.legal_prh_hit or sc.legal_ytj_hit:
                score_line += f"⚠️ Legal PRH={sc.legal_prh_hit} YTJ={sc.legal_ytj_hit}\n"
        ev_text = "\n".join(f"  {e.created_at.strftime('%m-%d %H:%M')} {e.event_type}" for e in evs) or "  —"
        text = (
            f"<b>{fl}{_esc(domain)}</b>\n"
            f"Tila:    {d.lifecycle_state}\n"
            f"Hinta:   {d.asking_price_eur or '—'} €\n"
            f"Tags:    {_esc(d.tags or '—')}\n"
            f"CF zone: {d.cf_zone_id or '—'}\n"
            f"Exp:     {d.expires_at.strftime('%Y-%m-%d') if d.expires_at else '—'}\n"
            f"{score_line}"
            f"<b>Events:</b>\n{ev_text}"
        )
        await update.message.reply_text(text, parse_mode="HTML")
    except Exception as exc:
        await update.message.reply_text(f"❌ {_esc(exc)}", parse_mode="HTML")


async def cmd_price(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = parse_args(context.args)
    domain = args.get("_0",""); price = args.int("_1")
    if not domain or not price:
        await update.message.reply_text("Usage: /price domain.fi EUR"); return
    if not domain.endswith(".fi"): domain += ".fi"
    try:
        from src.services.domain_service import set_price
        set_price(domain, price)
        await update.message.reply_text(f"✅ {_esc(domain)} → {price} €", parse_mode="HTML")
    except Exception as exc:
        await update.message.reply_text(f"❌ {_esc(exc)}", parse_mode="HTML")


async def cmd_tag(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = parse_args(context.args)
    domain = args.get("_0",""); tags_s = args.get("_1","")
    if not domain or not tags_s:
        await update.message.reply_text("Usage: /tag domain.fi tag1,tag2"); return
    if not domain.endswith(".fi"): domain += ".fi"
    try:
        from src.services.domain_service import set_tags
        tags = [t.strip() for t in tags_s.split(",") if t.strip()]
        set_tags(domain, tags)
        await update.message.reply_text(f"✅ {_esc(domain)}: {_esc(', '.join(tags))}", parse_mode="HTML")
    except Exception as exc:
        await update.message.reply_text(f"❌ {_esc(exc)}", parse_mode="HTML")


async def cmd_super(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = parse_args(context.args)
    domain = args.get("_0",""); on = args.bool_("_1", True)
    if not domain:
        await update.message.reply_text("Usage: /super domain.fi [on|off]"); return
    if not domain.endswith(".fi"): domain += ".fi"
    try:
        from src.services.domain_service import set_super_premium
        set_super_premium(domain, on)
        await update.message.reply_text(f"✅ Super {'⭐' if on else 'off'}: {_esc(domain)}", parse_mode="HTML")
    except Exception as exc:
        await update.message.reply_text(f"❌ {_esc(exc)}", parse_mode="HTML")


async def cmd_sedo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    /sedo domain price
    Sets the asking price and lists the domain on Sedo at that fixed price.
    Min price is the same as asking (fixed price, no negotiation).
    """
    args   = parse_args(context.args)
    domain = args.get("_0", "")
    price  = args.int("_1")
    if not domain or not price:
        await update.message.reply_text("Usage: /sedo domain.fi EUR  (e.g. /sedo koira 3500)")
        return
    if price < 2500:
        await update.message.reply_text("❌ Minimum price is €2500.")
        return
    if not domain.endswith(".fi"):
        domain += ".fi"
    try:
        from src.services.domain_service import set_price
        set_price(domain, price)

        from src.app.settings import settings
        if not settings.sedo_partner_id:
            await update.message.reply_text(
                f"✅ Price set: <b>{_esc(domain)}</b> → {price} €\n"
                f"⚠️ Sedo partner ID not configured — listing skipped.",
                parse_mode="HTML"
            )
            return

        from src.connectors.marketplace_sedo import SedoError, add_domain
        add_domain(domain, price=float(price), min_price=float(price), fixed=True)
        await update.message.reply_text(
            f"✅ <b>{_esc(domain)}</b> listed on Sedo at <b>€{price}</b> (fixed)",
            parse_mode="HTML"
        )
    except Exception as exc:
        await update.message.reply_text(f"❌ {_esc(exc)}", parse_mode="HTML")


async def cmd_prune(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = parse_args(context.args)
    domain = args.get("_0",""); on = args.bool_("_1", True)
    if not domain:
        await update.message.reply_text("Usage: /prune domain.fi [on|off]"); return
    if not domain.endswith(".fi"): domain += ".fi"
    try:
        from src.services.domain_service import set_prune
        set_prune(domain, on)
        await update.message.reply_text(f"✅ Prune {'🗑 on' if on else 'off'}: {_esc(domain)}", parse_mode="HTML")
    except Exception as exc:
        await update.message.reply_text(f"❌ {_esc(exc)}", parse_mode="HTML")
