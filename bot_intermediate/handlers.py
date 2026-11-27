"""Command and error handlers for the Intermediate Telegram Bot."""

import asyncio
import logging
import sqlite3

from telegram import Update
from telegram.error import BadRequest, Forbidden, RetryAfter, TelegramError
from telegram.ext import ContextTypes

from config import Config
from database import Database
from validators import (
    is_admin,
    validate_broadcast_payload,
    validate_registered_user,
)

logger = logging.getLogger("bot_intermediate.handlers")


def _get_services(context: ContextTypes.DEFAULT_TYPE) -> tuple[Config, Database]:
    config: Config = context.application.bot_data["config"]
    db: Database = context.application.bot_data["db"]
    return config, db


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Register or update the user in SQLite and send a welcome message."""
    if not update.effective_message or not update.effective_user:
        return

    config, db = _get_services(context)
    tg_user = update.effective_user
    if tg_user.is_bot:
        return

    role = "admin" if tg_user.id in config.admin_ids else "user"
    try:
        record, is_new = db.upsert_user(
            user_id=tg_user.id,
            username=tg_user.username,
            first_name=tg_user.first_name or "Pengguna",
            last_name=tg_user.last_name,
            role=role,
        )
        action = "register" if is_new else "start_return"
        db.log_activity(record.user_id, action, f"role={record.role}")
        logger.info("User %s (%s) %s", record.user_id, record.username, action)
    except sqlite3.Error as exc:
        logger.exception("Database error saat /start user %s: %s", tg_user.id, exc)
        await update.effective_message.reply_text(
            "Terjadi gangguan database saat pendaftaran. Silakan coba lagi."
        )
        return

    status_msg = (
        "Akun Anda berhasil didaftarkan."
        if is_new
        else "Selamat datang kembali, data profil Anda telah diperbarui."
    )
    await update.effective_message.reply_text(
        f"Halo, {record.first_name}!\n\n"
        f"{status_msg}\n"
        f"Role Anda: {record.role}\n\n"
        "Ketik /profile untuk melihat profil atau /help untuk daftar perintah."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show user commands, plus admin commands when sender is an admin."""
    if not update.effective_message or not update.effective_user:
        return

    config, db = _get_services(context)
    lines = [
        "Daftar Perintah Bot Menengah:",
        "/start - Registrasi atau perbarui profil pengguna",
        "/profile - Melihat profil dan riwayat interaksi Anda",
        "/help - Menampilkan pesan bantuan ini",
    ]
    if is_admin(update.effective_user.id, config, db):
        lines.extend(
            [
                "",
                "Perintah Khusus Admin:",
                "/broadcast <pesan> - Kirim pesan massal ke semua pengguna aktif",
                "(Bisa juga reply pesan lalu ketik /broadcast)",
                "/stats - Menampilkan statistik pengguna dan broadcast",
            ]
        )

    await update.effective_message.reply_text("\n".join(lines))


async def profile_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Display stored user metadata after validating registration."""
    if not update.effective_message or not update.effective_user:
        return

    _, db = _get_services(context)
    record = validate_registered_user(update, db)
    if record is None:
        await update.effective_message.reply_text(
            "Anda belum terdaftar di sistem. Jalankan /start terlebih dahulu."
        )
        return

    db.touch_user(record.user_id)
    db.log_activity(record.user_id, "view_profile", "")
    full_name = " ".join(
        p for p in (record.first_name, record.last_name) if p
    ).strip()
    username_display = f"@{record.username}" if record.username else "-"
    status_display = "Aktif" if record.is_active else "Nonaktif"

    text = (
        "Profil Pengguna:\n"
        f"- User ID: {record.user_id}\n"
        f"- Nama: {full_name}\n"
        f"- Username: {username_display}\n"
        f"- Role: {record.role}\n"
        f"- Status: {status_display}\n"
        f"- Terdaftar (UTC): {record.registered_at}\n"
        f"- Terakhir aktif (UTC): {record.last_seen_at}\n"
        f"- Total interaksi: {record.interaction_count + 1}"
    )
    await update.effective_message.reply_text(text)


async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Display user and broadcast statistics (admin only)."""
    if not update.effective_message or not update.effective_user:
        return

    config, db = _get_services(context)
    sender_id = update.effective_user.id
    if not is_admin(sender_id, config, db):
        db.log_activity(sender_id, "unauthorized_stats", "Akses ditolak")
        logger.warning("Akses /stats ditolak untuk user %s", sender_id)
        await update.effective_message.reply_text(
            "Akses ditolak. Perintah /stats hanya untuk admin."
        )
        return

    stats = db.get_stats()
    db.log_activity(sender_id, "view_stats", "")
    text = (
        "Statistik Bot Menengah:\n"
        f"- Total pengguna terdaftar: {stats['total_users']}\n"
        f"- Pengguna aktif: {stats['active_users']}\n"
        f"- Pengguna nonaktif/blokir: {stats['inactive_users']}\n"
        f"- Jumlah admin: {stats['admin_count']}\n"
        f"- Registrasi hari ini (UTC): {stats['new_today']}\n"
        f"- Total broadcast terkirim: {stats['total_broadcasts']}\n"
        f"- Total log aktivitas: {stats['total_activities']}"
    )
    await update.effective_message.reply_text(text)


async def broadcast_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Send a mass message to all active users (admin only)."""
    if not update.effective_message or not update.effective_user:
        return

    config, db = _get_services(context)
    sender_id = update.effective_user.id
    if not is_admin(sender_id, config, db):
        db.log_activity(sender_id, "unauthorized_broadcast", "Akses ditolak")
        logger.warning("Akses /broadcast ditolak untuk user %s", sender_id)
        await update.effective_message.reply_text(
            "Akses ditolak. Perintah /broadcast hanya untuk admin."
        )
        return

    arg_text = " ".join(context.args).strip() if context.args else ""
    reply_msg = update.effective_message.reply_to_message
    raw_text = arg_text
    if not raw_text and reply_msg:
        raw_text = (reply_msg.text or reply_msg.caption or "").strip()

    valid, result_or_err = validate_broadcast_payload(raw_text)
    if not valid:
        await update.effective_message.reply_text(
            f"{result_or_err}\n"
            "Contoh: /broadcast Halo semua, sistem akan maintenance pukul 22:00 WIB.\n"
            "Atau reply sebuah pesan teks lalu ketik /broadcast."
        )
        return

    target_ids = db.get_active_user_ids()
    if not target_ids:
        await update.effective_message.reply_text(
            "Belum ada pengguna aktif yang terdaftar untuk dikirimi broadcast."
        )
        return

    status_message = await update.effective_message.reply_text(
        f"Memulai broadcast ke {len(target_ids)} pengguna aktif..."
    )

    sent_count = 0
    failed_count = 0
    deactivated_count = 0

    for uid in target_ids:
        try:
            await context.bot.send_message(chat_id=uid, text=result_or_err)
            sent_count += 1
        except RetryAfter as exc:
            wait_seconds = float(exc.retry_after) + 0.5
            logger.warning("Rate limit Telegram, menunggu %.1f detik", wait_seconds)
            await asyncio.sleep(wait_seconds)
            try:
                await context.bot.send_message(chat_id=uid, text=result_or_err)
                sent_count += 1
            except TelegramError as retry_exc:
                failed_count += 1
                logger.error("Gagal retry ke %s: %s", uid, retry_exc)
        except Forbidden:
            # Mark blocked users inactive so future broadcasts skip them.
            db.set_user_active(uid, False)
            deactivated_count += 1
            failed_count += 1
            logger.info("User %s memblokir bot, status diubah ke nonaktif", uid)
        except BadRequest as exc:
            failed_count += 1
            logger.error("BadRequest saat kirim ke %s: %s", uid, exc)
        except TelegramError as exc:
            failed_count += 1
            logger.error("TelegramError saat kirim ke %s: %s", uid, exc)

        # Keep send pace well below Telegram's global 30 msg/sec threshold.
        await asyncio.sleep(0.05)

    db.save_broadcast_history(
        admin_id=sender_id,
        message_preview=result_or_err,
        total_targets=len(target_ids),
        sent_count=sent_count,
        failed_count=failed_count,
        deactivated_count=deactivated_count,
    )
    db.log_activity(
        sender_id,
        "broadcast",
        f"targets={len(target_ids)}, sent={sent_count}, failed={failed_count}",
    )

    await status_message.edit_text(
        "Broadcast selesai.\n"
        f"- Total target: {len(target_ids)}\n"
        f"- Berhasil terkirim: {sent_count}\n"
        f"- Gagal: {failed_count}\n"
        f"- Dinonaktifkan (blokir bot): {deactivated_count}"
    )


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Catch unhandled errors globally and inform the user when possible."""
    logger.exception("Unhandled error pada update %s: %s", update, context.error)
    if isinstance(update, Update) and update.effective_message:
        try:
            await update.effective_message.reply_text(
                "Terjadi kesalahan internal saat memproses permintaan Anda. "
                "Tim kami telah mencatat error ini."
            )
        except TelegramError:
            pass


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
