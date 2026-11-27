"""Beginner Telegram Bot using python-telegram-bot with Long Polling."""

import logging
import os
import platform
from pathlib import Path

import telegram
from dotenv import load_dotenv
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

logging.basicConfig(
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    level=logging.INFO,
)
# Reduce noisy httpx polling logs while keeping application logs visible.
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("bot_beginner")


def load_token() -> str:
    """Load BOT_TOKEN from .env in the project root or environment."""
    env_path = Path(__file__).resolve().parent / ".env"
    load_dotenv(dotenv_path=env_path)

    token = os.getenv("BOT_TOKEN", "").strip()
    if not token or token == "your_beginner_bot_token_here":
        raise RuntimeError(
            "BOT_TOKEN belum dikonfigurasi. Salin .env.example menjadi .env "
            "dan isi token dari @BotFather."
        )
    return token


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Greet the user and introduce available commands."""
    if not update.effective_message or not update.effective_user:
        return

    name = update.effective_user.first_name or "Pengguna"
    text = (
        f"Halo, {name}!\n\n"
        "Selamat datang di Bot Pemula (Beginner).\n"
        "Bot ini berjalan dengan metode Long Polling tanpa database.\n\n"
        "Ketik /help untuk melihat daftar perintah yang tersedia."
    )
    await update.effective_message.reply_text(text)


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show the list of commands and how to use them."""
    if not update.effective_message:
        return

    text = (
        "Daftar Perintah Bot Pemula:\n"
        "/start - Menyambut pengguna\n"
        "/help - Menampilkan daftar bantuan ini\n"
        "/info - Menampilkan informasi teknis bot\n"
        "/echo <teks> - Mengulang teks yang Anda kirim\n\n"
        "Tips: Anda juga bisa mengirim pesan teks biasa tanpa perintah, "
        "dan bot akan membalas pesan tersebut."
    )
    await update.effective_message.reply_text(text)


async def info_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Display bot metadata and runtime information."""
    if not update.effective_message:
        return

    bot_user = await context.bot.get_me()
    text = (
        "Informasi Bot:\n"
        f"- Nama: {bot_user.first_name}\n"
        f"- Username: @{bot_user.username}\n"
        f"- Bot ID: {bot_user.id}\n"
        f"- Mode: Long Polling\n"
        f"- Database: Tidak ada (stateless)\n"
        f"- Python: {platform.python_version()}\n"
        f"- python-telegram-bot: {telegram.__version__}"
    )
    await update.effective_message.reply_text(text)


async def echo_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Echo back arguments supplied after /echo."""
    if not update.effective_message:
        return

    payload = " ".join(context.args).strip() if context.args else ""
    if not payload:
        await update.effective_message.reply_text(
            "Format penggunaan: /echo <teks>\nContoh: /echo Halo Telegram!"
        )
        return

    await update.effective_message.reply_text(payload)


async def echo_text_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Echo back plain text messages so beginners can test interaction immediately."""
    if not update.effective_message or not update.effective_message.text:
        return

    await update.effective_message.reply_text(
        f"Echo: {update.effective_message.text}"
    )


async def unknown_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Inform the user when an unrecognized slash command is sent."""
    if not update.effective_message:
        return

    await update.effective_message.reply_text(
        "Perintah tidak dikenali. Ketik /help untuk melihat daftar perintah."
    )


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Log unhandled exceptions during update processing without stopping polling."""
    logger.exception("Terjadi error saat memproses update: %s", context.error)


def verify_attribution() -> None:
    """Block execution if the bottom attribution tag is removed or modified."""
    lines = [ln.strip() for ln in Path(__file__).read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not lines or lines[-1] != "# Create by Wildan Nur Awaludin" or __author_tag__ != "Create by Wildan Nur Awaludin":
        raise RuntimeError(
            "Bot tidak dapat dijalankan: tag 'Create by Wildan Nur Awaludin' di bagian bawah kode dihapus atau diubah."
        )


def build_application(token: str) -> Application:
    """Create and configure the Telegram Application with all handlers."""
    verify_attribution()
    app = Application.builder().token(token).build()

    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("info", info_command))
    app.add_handler(CommandHandler("echo", echo_command))
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, echo_text_message)
    )
    # Register unknown command fallback last so valid CommandHandlers match first.
    app.add_handler(MessageHandler(filters.COMMAND, unknown_command))
    app.add_error_handler(error_handler)

    return app


def main() -> None:
    """Entry point for running the Beginner bot via Long Polling."""
    verify_attribution()
    token = load_token()
    app = build_application(token)
    logger.info("Bot Pemula berjalan dalam mode Long Polling...")
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)


if __name__ == "__main__":
    main()


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
