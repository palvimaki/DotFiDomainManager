"""Telegram kanban commands: /kanban, /card, /doing, /done."""
from telegram import Update
from telegram.ext import ContextTypes

from src.telegram._parse import parse_args


def _esc(s: str) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


async def cmd_kanban(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    try:
        from src.app.db import get_session
        from src.services.kanban_service import list_cards
        with get_session() as session:
            cards = list_cards(session)

        sections: dict[str, list] = {"todo": [], "doing": [], "done": []}
        for c in cards:
            sections.setdefault(c.column, []).append(c)

        labels = {"todo": "📋 To Do", "doing": "🔄 Doing", "done": "✅ Done"}
        lines  = []
        for col, label in labels.items():
            col_cards = sections.get(col, [])
            lines.append(f"\n<b>{label}</b>")
            if col_cards:
                for c in col_cards:
                    lines.append(f"  #{c.id} {_esc(c.text)}")
            else:
                lines.append("  —")

        await update.message.reply_text("\n".join(lines), parse_mode="HTML")
    except Exception as exc:
        await update.message.reply_text(f"❌ {_esc(exc)}", parse_mode="HTML")


async def cmd_card(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = parse_args(context.args)
    text = args.rest(0)
    if not text:
        await update.message.reply_text("Usage: /card Teksti..."); return
    try:
        from src.services.kanban_service import add_card
        card = add_card(text)
        await update.message.reply_text(f"✅ Kortti #{card.id} lisätty: {_esc(text)}", parse_mode="HTML")
    except Exception as exc:
        await update.message.reply_text(f"❌ {_esc(exc)}", parse_mode="HTML")


async def cmd_doing(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = parse_args(context.args)
    card_id = args.int("_0")
    if not card_id:
        await update.message.reply_text("Usage: /doing ID"); return
    try:
        from src.services.kanban_service import move_card
        move_card(card_id, "doing")
        await update.message.reply_text(f"✅ #{card_id} → Doing 🔄", parse_mode="HTML")
    except Exception as exc:
        await update.message.reply_text(f"❌ {_esc(exc)}", parse_mode="HTML")


async def cmd_done(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = parse_args(context.args)
    card_id = args.int("_0")
    if not card_id:
        await update.message.reply_text("Usage: /done ID"); return
    try:
        from src.services.kanban_service import move_card
        move_card(card_id, "done")
        await update.message.reply_text(f"✅ #{card_id} → Done ✅", parse_mode="HTML")
    except Exception as exc:
        await update.message.reply_text(f"❌ {_esc(exc)}", parse_mode="HTML")
