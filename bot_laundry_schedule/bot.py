"""Entry point for Laundry Kiloan Scheduling & Registration Telegram Bot."""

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
from database import ScheduleDatabase
from handlers import (
    admin_jadwal_command,
    build_conversations,
    callback_router,
    error_handler,
    help_command,
    jadwal_command,
    start_command,
    text_router,
    tiket_command,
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

    db = ScheduleDatabase(config.db_path, slot_capacity_kg=config.daily_slot_capacity_kg)
    db.init_schema()

    app = Application.builder().token(config.bot_token).build()
    app.bot_data["config"] = config
    app.bot_data["db"] = db

    for conv in build_conversations():
        app.add_handler(conv)
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("jadwal", jadwal_command))
    app.add_handler(CommandHandler("tiket", tiket_command))
    app.add_handler(CommandHandler("admin_jadwal", admin_jadwal_command))
    app.add_handler(CallbackQueryHandler(callback_router, pattern=r"^lks:"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_router))
    app.add_error_handler(error_handler)

    logging.getLogger("bot_laundry_schedule").info("Bot Penjadwalan Laundry Kiloan aktif.")
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)


if __name__ == "__main__":
    main()


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
