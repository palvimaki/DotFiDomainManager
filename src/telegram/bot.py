"""
Telegram bot entry point.

Run as: python -m src.telegram.bot
or via systemd dotfi-bot.service.
"""
import logging

from telegram.ext import Application, CommandHandler

from src.app.settings import settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(name)s %(levelname)s %(message)s",
)
logger = logging.getLogger(__name__)


def build_application() -> Application:
    from src.telegram.handlers_admin   import cmd_help, cmd_status
    from src.telegram.handlers_domains import (
        cmd_whois, cmd_register, cmd_catch,
        cmd_inventory, cmd_search, cmd_show,
        cmd_price, cmd_tag, cmd_super, cmd_prune, cmd_sedo,
    )
    from src.telegram.handlers_drops   import cmd_drops, cmd_today, cmd_tomorrow, cmd_dayafter, cmd_drops_week
    from src.telegram.handlers_legal   import cmd_ytj, cmd_prh
    from src.telegram.handlers_logs    import cmd_log, cmd_tail, cmd_cert
    from src.telegram.handlers_kanban  import cmd_kanban, cmd_card, cmd_doing, cmd_done
    from src.telegram.handlers_leads   import cmd_leads, cmd_lead
    from src.telegram.handlers_marketplace import cmd_market

    app = Application.builder().token(settings.telegram_bot_token).build()

    app.add_handler(CommandHandler("help",      cmd_help))
    app.add_handler(CommandHandler("status",    cmd_status))

    app.add_handler(CommandHandler("whois",     cmd_whois))
    app.add_handler(CommandHandler("register",  cmd_register))
    app.add_handler(CommandHandler("catch",     cmd_catch))
    app.add_handler(CommandHandler("inventory", cmd_inventory))
    app.add_handler(CommandHandler("search",    cmd_search))
    app.add_handler(CommandHandler("show",      cmd_show))
    app.add_handler(CommandHandler("price",     cmd_price))
    app.add_handler(CommandHandler("tag",       cmd_tag))
    app.add_handler(CommandHandler("super",     cmd_super))
    app.add_handler(CommandHandler("prune",     cmd_prune))
    app.add_handler(CommandHandler("sedo",      cmd_sedo))
    app.add_handler(CommandHandler("market",    cmd_market))

    app.add_handler(CommandHandler("drops",     cmd_drops))
    app.add_handler(CommandHandler("today",     cmd_today))
    app.add_handler(CommandHandler("tomorrow",  cmd_tomorrow))
    app.add_handler(CommandHandler("dayafter",  cmd_dayafter))
    app.add_handler(CommandHandler("dropweek",  cmd_drops_week))

    app.add_handler(CommandHandler("ytj",       cmd_ytj))
    app.add_handler(CommandHandler("prh",       cmd_prh))

    app.add_handler(CommandHandler("leads",     cmd_leads))
    app.add_handler(CommandHandler("lead",      cmd_lead))

    app.add_handler(CommandHandler("log",       cmd_log))
    app.add_handler(CommandHandler("tail",      cmd_tail))
    app.add_handler(CommandHandler("cert",      cmd_cert))

    app.add_handler(CommandHandler("kanban",    cmd_kanban))
    app.add_handler(CommandHandler("card",      cmd_card))
    app.add_handler(CommandHandler("doing",     cmd_doing))
    app.add_handler(CommandHandler("done",      cmd_done))

    return app


def main() -> None:
    if not settings.telegram_bot_token:
        raise SystemExit("TELEGRAM_BOT_TOKEN not set")

    logger.info("Starting dotfi bot…")
    app = build_application()
    app.run_polling(allowed_updates=["message"])


if __name__ == "__main__":
    main()
