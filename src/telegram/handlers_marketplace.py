"""
Telegram handlers for marketplace operations.

Commands:
  /market list domain price [marketplace]  — list on a marketplace (or all configured)
  /market update domain price [marketplace] — update price
  /market remove domain [marketplace]       — remove listing
  /market show domain                       — show listings across all marketplaces
  /market status                            — show configured marketplaces
  /sedo domain price                        — shortcut: list on Sedo (legacy, kept for convenience)
"""
import logging
from html import escape as _esc

from telegram import Update
from telegram.ext import ContextTypes

from src.telegram._parse import parse_args

logger = logging.getLogger(__name__)


def _ensure_tld(domain: str) -> str:
    if "." not in domain:
        domain += ".fi"
    return domain


def _import_marketplaces():
    """Import all marketplace modules so they register themselves."""
    # Each module uses @register_marketplace on import
    import src.connectors.marketplace_sedo     # noqa: F401
    import src.connectors.marketplace_godaddy  # noqa: F401
    import src.connectors.marketplace_dan      # noqa: F401


async def cmd_market(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    /market <action> <args...>
    Dispatcher for marketplace subcommands.
    """
    _import_marketplaces()
    from src.connectors.marketplace_base import (
        MarketplaceError, get_configured_marketplaces, get_marketplace,
    )

    args = context.args or []
    if not args:
        await update.message.reply_text(
            "<b>Marketplace commands:</b>\n"
            "/market list &lt;domain&gt; &lt;price&gt; [marketplace]\n"
            "/market update &lt;domain&gt; &lt;price&gt; [marketplace]\n"
            "/market remove &lt;domain&gt; [marketplace]\n"
            "/market show &lt;domain&gt;\n"
            "/market status",
            parse_mode="HTML",
        )
        return

    action = args[0].lower()
    rest = args[1:]

    if action == "status":
        await _market_status(update)
    elif action == "list":
        await _market_list(update, rest)
    elif action == "update":
        await _market_update(update, rest)
    elif action == "remove":
        await _market_remove(update, rest)
    elif action == "show":
        await _market_show(update, rest)
    else:
        await update.message.reply_text(f"Unknown action: {_esc(action)}. Use /market for help.", parse_mode="HTML")


async def _market_status(update: Update) -> None:
    from src.connectors.marketplace_base import MARKETPLACE_REGISTRY

    lines = ["<b>Marketplace connectors:</b>\n"]
    for name, cls in sorted(MARKETPLACE_REGISTRY.items()):
        inst = cls()
        status = "configured" if inst.is_configured() else "not configured"
        lines.append(f"  {name}: {status}")

    await update.message.reply_text("\n".join(lines), parse_mode="HTML")


async def _market_list(update: Update, args: list[str]) -> None:
    from src.connectors.marketplace_base import MarketplaceError, get_configured_marketplaces, get_marketplace

    if len(args) < 2:
        await update.message.reply_text("Usage: /market list domain.fi 500 [sedo|godaddy|dan]")
        return

    domain = _ensure_tld(args[0])
    try:
        price = float(args[1])
    except ValueError:
        await update.message.reply_text("Price must be a number.")
        return

    marketplace_name = args[2].lower() if len(args) > 2 else None

    try:
        if marketplace_name:
            mp = get_marketplace(marketplace_name)
            listing = mp.list_domain(domain, price)
            await update.message.reply_text(
                f"Listed <b>{_esc(domain)}</b> on {listing.marketplace} at <b>{listing.currency} {price:.0f}</b>",
                parse_mode="HTML",
            )
        else:
            # List on all configured marketplaces
            mps = get_configured_marketplaces()
            if not mps:
                await update.message.reply_text("No marketplaces configured. Set API keys in .env.")
                return

            # Also set price in local DB
            try:
                from src.services.domain_service import set_price
                set_price(domain, int(price))
            except Exception:
                pass

            results = []
            errors = []
            for mp in mps:
                try:
                    listing = mp.list_domain(domain, price)
                    results.append(f"  {listing.marketplace}: listed")
                except MarketplaceError as exc:
                    errors.append(f"  {mp.name}: {exc}")

            lines = [f"<b>{_esc(domain)}</b> at <b>EUR {price:.0f}</b>\n"]
            if results:
                lines.extend(results)
            if errors:
                lines.append("\nErrors:")
                lines.extend(errors)

            await update.message.reply_text("\n".join(lines), parse_mode="HTML")

    except MarketplaceError as exc:
        await update.message.reply_text(f"Error: {_esc(str(exc))}", parse_mode="HTML")


async def _market_update(update: Update, args: list[str]) -> None:
    from src.connectors.marketplace_base import MarketplaceError, get_configured_marketplaces, get_marketplace

    if len(args) < 2:
        await update.message.reply_text("Usage: /market update domain.fi 800 [sedo|godaddy|dan]")
        return

    domain = _ensure_tld(args[0])
    try:
        price = float(args[1])
    except ValueError:
        await update.message.reply_text("Price must be a number.")
        return

    marketplace_name = args[2].lower() if len(args) > 2 else None

    try:
        if marketplace_name:
            mp = get_marketplace(marketplace_name)
            listing = mp.update_listing(domain, price)
            await update.message.reply_text(
                f"Updated <b>{_esc(domain)}</b> on {listing.marketplace} -> <b>{price:.0f}</b>",
                parse_mode="HTML",
            )
        else:
            mps = get_configured_marketplaces()
            if not mps:
                await update.message.reply_text("No marketplaces configured.")
                return

            try:
                from src.services.domain_service import set_price
                set_price(domain, int(price))
            except Exception:
                pass

            results = []
            errors = []
            for mp in mps:
                try:
                    mp.update_listing(domain, price)
                    results.append(f"  {mp.name}: updated")
                except MarketplaceError as exc:
                    errors.append(f"  {mp.name}: {exc}")

            lines = [f"<b>{_esc(domain)}</b> -> <b>EUR {price:.0f}</b>\n"]
            if results:
                lines.extend(results)
            if errors:
                lines.append("\nErrors:")
                lines.extend(errors)

            await update.message.reply_text("\n".join(lines), parse_mode="HTML")

    except MarketplaceError as exc:
        await update.message.reply_text(f"Error: {_esc(str(exc))}", parse_mode="HTML")


async def _market_remove(update: Update, args: list[str]) -> None:
    from src.connectors.marketplace_base import MarketplaceError, get_configured_marketplaces, get_marketplace

    if not args:
        await update.message.reply_text("Usage: /market remove domain.fi [sedo|godaddy|dan]")
        return

    domain = _ensure_tld(args[0])
    marketplace_name = args[1].lower() if len(args) > 1 else None

    try:
        if marketplace_name:
            mp = get_marketplace(marketplace_name)
            mp.remove_listing(domain)
            await update.message.reply_text(
                f"Removed <b>{_esc(domain)}</b> from {mp.name}",
                parse_mode="HTML",
            )
        else:
            mps = get_configured_marketplaces()
            if not mps:
                await update.message.reply_text("No marketplaces configured.")
                return

            results = []
            errors = []
            for mp in mps:
                try:
                    mp.remove_listing(domain)
                    results.append(f"  {mp.name}: removed")
                except MarketplaceError as exc:
                    errors.append(f"  {mp.name}: {exc}")

            lines = [f"<b>{_esc(domain)}</b> delisted\n"]
            if results:
                lines.extend(results)
            if errors:
                lines.append("\nErrors:")
                lines.extend(errors)

            await update.message.reply_text("\n".join(lines), parse_mode="HTML")

    except MarketplaceError as exc:
        await update.message.reply_text(f"Error: {_esc(str(exc))}", parse_mode="HTML")


async def _market_show(update: Update, args: list[str]) -> None:
    from src.connectors.marketplace_base import MarketplaceError, get_configured_marketplaces

    if not args:
        await update.message.reply_text("Usage: /market show domain.fi")
        return

    domain = _ensure_tld(args[0])
    mps = get_configured_marketplaces()
    if not mps:
        await update.message.reply_text("No marketplaces configured.")
        return

    lines = [f"<b>{_esc(domain)}</b> listings:\n"]
    found = False
    for mp in mps:
        try:
            listing = mp.get_listing(domain)
            if listing:
                found = True
                price_str = f"{listing.currency} {listing.price:.0f}"
                lines.append(f"  {mp.name}: {price_str}")
                if listing.url:
                    lines.append(f"    {listing.url}")
            else:
                lines.append(f"  {mp.name}: not listed")
        except MarketplaceError as exc:
            lines.append(f"  {mp.name}: error — {exc}")

    if not found:
        lines.append("\nNot listed on any marketplace.")

    await update.message.reply_text("\n".join(lines), parse_mode="HTML")
