"""Entry point for Integrated Waste Management & Bank Sampah Telegram Bot."""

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
from database import WasteDatabase
from handlers import (
    admin_sampah_command,
    build_conversations,
    callback_router,
    error_handler,
    harga_sampah_command,
    help_command,
    saldo_command,
    start_command,
    statistik_sampah_command,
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

    db = WasteDatabase(config.db_path)
    db.init_schema_and_seed()

    app = Application.builder().token(config.bot_token).build()
    app.bot_data["config"] = config
    app.bot_data["db"] = db

    for conv in build_conversations():
        app.add_handler(conv)
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("harga_sampah", harga_sampah_command))
    app.add_handler(CommandHandler("saldo", saldo_command))
    app.add_handler(CommandHandler("statistik_sampah", statistik_sampah_command))
    app.add_handler(CommandHandler("admin_sampah", admin_sampah_command))
    app.add_handler(CallbackQueryHandler(callback_router, pattern=r"^smp:"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_router))
    app.add_error_handler(error_handler)

    logging.getLogger("bot_waste_mgmt").info("Bot Pengelolaan Sampah aktif.")
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)


if __name__ == "__main__":
    main()


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
