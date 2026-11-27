"""Entry point for the Intermediate Telegram Bot."""

import logging
from logging.handlers import RotatingFileHandler

from telegram import Update
from telegram.ext import Application, CommandHandler

from attribution import verify_attribution
from config import Config, load_config
from database import Database
from handlers import (
    broadcast_command,
    error_handler,
    help_command,
    profile_command,
    start_command,
    stats_command,
)


def setup_logging(config: Config) -> None:
    """Configure console and rotating file logging."""
    level = getattr(logging, config.log_level, logging.INFO)
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    )

    file_handler = RotatingFileHandler(
        config.log_path,
        maxBytes=2 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.setLevel(level)
    root_logger.handlers.clear()
    root_logger.addHandler(file_handler)
    root_logger.addHandler(stream_handler)

    logging.getLogger("httpx").setLevel(logging.WARNING)


def build_application(config: Config, db: Database) -> Application:
    """Construct the Telegram Application and bind dependencies."""
    app = Application.builder().token(config.bot_token).build()
    app.bot_data["config"] = config
    app.bot_data["db"] = db

    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("profile", profile_command))
    app.add_handler(CommandHandler("stats", stats_command))
    app.add_handler(CommandHandler("broadcast", broadcast_command))
    app.add_error_handler(error_handler)
    return app


def main() -> None:
    verify_attribution()
    config = load_config()
    setup_logging(config)
    logger = logging.getLogger("bot_intermediate")

    db = Database(config.db_path)
    db.init_schema()

    app = build_application(config, db)
    logger.info(
        "Bot Menengah berjalan (Long Polling) | DB: %s | Admins: %s",
        config.db_path,
        sorted(config.admin_ids),
    )
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)


if __name__ == "__main__":
    main()


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
