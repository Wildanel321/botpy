"""Global error handler recording structured audit events."""

import logging

from telegram import Update
from telegram.error import TelegramError
from telegram.ext import ContextTypes

logger = logging.getLogger("bot_advanced.handlers.errors")


async def global_error_handler(
    update: object, context: ContextTypes.DEFAULT_TYPE
) -> None:
    logger.exception(
        "Unhandled exception",
        exc_info=context.error,
        extra={"event": "unhandled_error"},
    )
    repo = context.application.bot_data.get("repo")
    user_id = (
        update.effective_user.id
        if isinstance(update, Update) and update.effective_user
        else None
    )
    if repo is not None:
        try:
            repo.record_audit(user_id, "unhandled_error", str(context.error))
        except Exception:
            pass

    if isinstance(update, Update) and update.effective_message:
        try:
            await update.effective_message.reply_text(
                "Terjadi kesalahan internal saat memproses permintaan. Error telah dicatat."
            )
        except TelegramError:
            pass


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
