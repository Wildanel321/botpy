"""Application bootstrap, background worker lifecycle, and Long Polling runner."""

import logging
import time

from telegram import Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler

from app.attribution import verify_attribution
from app.config import BASE_DIR, Settings, load_settings
from app.db.repository import DatabaseRepository
from app.handlers.admin import admins_command, setrole_command
from app.handlers.broadcast import build_broadcast_conversation, jobs_command
from app.handlers.callbacks import callback_router
from app.handlers.dashboard import backup_command, bstats_command, dashboard_command
from app.handlers.errors import global_error_handler
from app.handlers.user import (
    help_command,
    menu_command,
    profile_command,
    start_command,
)
from app.logging_setup import configure_logging
from app.queue_worker import BroadcastQueueWorker
from app.scheduler import PersistentScheduler

logger = logging.getLogger("bot_advanced.main")


async def _post_init(application: Application) -> None:
    application.bot_data["worker"].start()
    application.bot_data["scheduler"].start()
    logger.info("Worker antrean dan scheduler aktif.", extra={"event": "startup"})


async def _post_shutdown(application: Application) -> None:
    await application.bot_data["scheduler"].stop()
    await application.bot_data["worker"].stop()
    logger.info("Worker dan scheduler dihentikan.", extra={"event": "shutdown"})


def build_application(settings: Settings) -> Application:
    """Wire repository, queue worker, scheduler, and handlers into Application."""
    repo = DatabaseRepository(settings.database_url, BASE_DIR)
    repo.init_schema()

    app = (
        Application.builder()
        .token(settings.bot_token)
        .post_init(_post_init)
        .post_shutdown(_post_shutdown)
        .build()
    )

    worker = BroadcastQueueWorker(
        bot=app.bot,
        repo=repo,
        rate_limit_per_sec=settings.rate_limit_per_sec,
        max_retries=settings.max_retries,
        retry_base_delay=settings.retry_base_delay,
    )
    scheduler = PersistentScheduler(settings=settings, repo=repo, worker=worker)

    app.bot_data["settings"] = settings
    app.bot_data["repo"] = repo
    app.bot_data["worker"] = worker
    app.bot_data["scheduler"] = scheduler
    app.bot_data["started_monotonic"] = time.monotonic()

    # Register ConversationHandler before generic CallbackQueryHandler so wizard callbacks match first.
    app.add_handler(build_broadcast_conversation())
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("menu", menu_command))
    app.add_handler(CommandHandler("profile", profile_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("dashboard", dashboard_command))
    app.add_handler(CommandHandler("bstats", bstats_command))
    app.add_handler(CommandHandler("jobs", jobs_command))
    app.add_handler(CommandHandler("backup", backup_command))
    app.add_handler(CommandHandler("admins", admins_command))
    app.add_handler(CommandHandler("setrole", setrole_command))
    app.add_handler(CallbackQueryHandler(callback_router))
    app.add_error_handler(global_error_handler)

    return app


def run() -> None:
    verify_attribution()
    settings = load_settings()
    configure_logging(settings.log_dir, settings.log_level, settings.bot_token)
    app = build_application(settings)
    logger.info(
        "Bot Profesional berjalan (Long Polling) | settings=%s",
        settings,
        extra={"event": "boot"},
    )
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
