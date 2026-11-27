"""Entry point for Agricultural Harvest Management Telegram Bot."""

import logging
from logging.handlers import RotatingFileHandler

from telegram import Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    MessageHandler,
    filters,
)

from attribution import verify_attribution
from config import load_config
from database import HarvestDatabase
from handlers import (
    build_harvest_conversation,
    callback_router,
    distribusi_command,
    error_handler,
    help_command,
    lahan_command,
    panen_terbaru_command,
    rekap_panen_command,
    start_command,
    text_router,
)


def main() -> None:
    verify_attribution()
    config = load_config()
    fmt = logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")
    fh = RotatingFileHandler(config.log_path, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    logging.basicConfig(level=getattr(logging, config.log_level, logging.INFO), handlers=[fh, sh])
    logging.getLogger("httpx").setLevel(logging.WARNING)

    db = HarvestDatabase(config.db_path)
    db.init_schema_and_seed()

    app = Application.builder().token(config.bot_token).build()
    app.bot_data["config"] = config
    app.bot_data["db"] = db

    app.add_handler(build_harvest_conversation())
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("lahan", lahan_command))
    app.add_handler(CommandHandler("rekap_panen", rekap_panen_command))
    app.add_handler(CommandHandler("panen_terbaru", panen_terbaru_command))
    app.add_handler(CommandHandler("distribusi", distribusi_command))
    app.add_handler(CallbackQueryHandler(callback_router, pattern=r"^panen:"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_router))
    app.add_error_handler(error_handler)

    logging.getLogger("bot_harvest").info("Bot Manajemen Hasil Panen aktif.")
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)


if __name__ == "__main__":
    main()


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
