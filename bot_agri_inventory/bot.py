"""Entry point for the Agricultural Inventory Auto-Reply Q&A Telegram Bot."""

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
from database import AgriDatabase
from handlers import (
    auto_reply_message,
    callback_handler,
    error_handler,
    help_command,
    keluar_stok_command,
    menipis_command,
    reload_kb_command,
    start_command,
    stok_command,
    tambah_faq_command,
    tambah_stok_command,
    tanya_command,
    topik_command,
)
from knowledge_engine import LocalKnowledgeEngine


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


def build_application(
    config: Config, db: AgriDatabase, engine: LocalKnowledgeEngine
) -> Application:
    app = Application.builder().token(config.bot_token).build()
    app.bot_data["config"] = config
    app.bot_data["db"] = db
    app.bot_data["engine"] = engine

    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("topik", topik_command))
    app.add_handler(CommandHandler("stok", stok_command))
    app.add_handler(CommandHandler("menipis", menipis_command))
    app.add_handler(CommandHandler("tanya", tanya_command))
    app.add_handler(CommandHandler("tambah_stok", tambah_stok_command))
    app.add_handler(CommandHandler("keluar_stok", keluar_stok_command))
    app.add_handler(CommandHandler("tambah_faq", tambah_faq_command))
    app.add_handler(CommandHandler("reload_kb", reload_kb_command))
    app.add_handler(CallbackQueryHandler(callback_handler, pattern=r"^agri:"))
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, auto_reply_message)
    )
    app.add_error_handler(error_handler)
    return app


def main() -> None:
    verify_attribution()
    config = load_config()
    setup_logging(config)
    logger = logging.getLogger("bot_agri")

    db = AgriDatabase(config.db_path)
    db.init_schema_and_seed(config.kb_path)
    engine = LocalKnowledgeEngine(config.kb_path, db, config)

    app = build_application(config, db, engine)
    logger.info(
        "Bot Inventaris Pertanian aktif (Long Polling) | FAQ=%d | AI=%s",
        len(engine.faqs),
        config.ai_mode,
    )
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)


if __name__ == "__main__":
    main()


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
