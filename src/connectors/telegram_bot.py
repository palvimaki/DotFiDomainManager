"""
Telegram bot bootstrap and send helpers.

The bot runs as a standalone process via systemd (dotfi-bot.service).
Handlers live in src/telegram/handlers_*.py and are registered here.

For fire-and-forget notifications from jobs/services, use send_message().
"""
from __future__ import annotations
import asyncio
import logging

from telegram import Bot
from telegram.error import TelegramError

from src.app.settings import settings

logger = logging.getLogger(__name__)

_bot: Bot | None = None


def get_bot() -> Bot:
    global _bot
    if _bot is None:
        if not settings.telegram_bot_token:
            raise RuntimeError("TELEGRAM_BOT_TOKEN not set")
        _bot = Bot(token=settings.telegram_bot_token)
    return _bot


def send_message(text: str, chat_id: str | None = None, parse_mode: str = "HTML") -> None:
    """
    Fire-and-forget message send from synchronous code (jobs, services).
    Creates a temporary event loop if none is running.
    """
    cid = chat_id or settings.telegram_admin_chat_id
    if not cid:
        logger.warning("No Telegram chat_id configured, dropping message")
        return

    async def _send() -> None:
        await get_bot().send_message(chat_id=cid, text=text, parse_mode=parse_mode)

    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            asyncio.ensure_future(_send())
        else:
            loop.run_until_complete(_send())
    except TelegramError as exc:
        logger.error("Telegram send failed: %s", exc)
    except Exception as exc:
        logger.error("Telegram send unexpected error: %s", exc)


def escape_html(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def bold(text: str) -> str:
    return f"<b>{escape_html(text)}</b>"


def code(text: str) -> str:
    return f"<code>{escape_html(text)}</code>"


def pre(text: str) -> str:
    return f"<pre>{escape_html(text)}</pre>"
