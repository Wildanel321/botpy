"""Entry point for the Laundry Telegram Bot with QRIS Static and WhatsApp Admin handoff."""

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
from config import Config, load_config
from database import LaundryDatabase
from handlers import (
    admin_orders_command,
    build_order_conversation,
    callback_router,
    error_handler,
    harga_command,
    payment_proof_photo_handler,
    qris_command,
    start_command,
    status_command,
    text_shortcut_router,
    wa_command,
)


def setup_logging(config: Config) -> None:
    level = getattr(logging, config.log_level, logging.INFO)
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    )
    file_handler = RotatingFileHandler(
        config.log_path, maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)
    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)

    root = logging.getLogger()
    root.setLevel(level)
    root.handlers.clear()
    root.addHandler(file_handler)
    root.addHandler(stream_handler)
    logging.getLogger("httpx").setLevel(logging.WARNING)


def build_application(config: Config, db: LaundryDatabase) -> Application:
    app = Application.builder().token(config.bot_token).build()
    app.bot_data["config"] = config
    app.bot_data["db"] = db

    app.add_handler(build_order_conversation())
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("harga", harga_command))
    app.add_handler(CommandHandler("qris", qris_command))
    app.add_handler(CommandHandler("status", status_command))
    app.add_handler(CommandHandler("wa", wa_command))
    app.add_handler(CommandHandler("admin_orders", admin_orders_command))
    app.add_handler(CallbackQueryHandler(callback_router, pattern=r"^ldr:"))
    app.add_handler(MessageHandler(filters.PHOTO, payment_proof_photo_handler))
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, text_shortcut_router)
    )
    app.add_error_handler(error_handler)
    return app


def main() -> None:
    verify_attribution()
    config = load_config()
    setup_logging(config)
    logger = logging.getLogger("bot_laundry")

    db = LaundryDatabase(config.db_path)
    db.init_schema_and_seed()

    app = build_application(config, db)
    logger.info(
        "Bot Laundry aktif (Long Polling) | Outlet=%s | WA=+%s",
        config.laundry_name,
        config.admin_wa_number,
    )
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)


if __name__ == "__main__":
    main()


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
