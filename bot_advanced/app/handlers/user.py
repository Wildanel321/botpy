"""User-facing handlers: /start, /help, /menu, /profile."""

import logging

from telegram import Update
from telegram.ext import ContextTypes

from app.keyboards import main_menu_keyboard
from app.security import Role, get_effective_role

logger = logging.getLogger("bot_advanced.handlers.user")


def format_profile_text(record, effective_role: Role) -> str:
    full_name = " ".join(
        part for part in (record.first_name, record.last_name) if part
    ).strip()
    username = f"@{record.username}" if record.username else "-"
    status = "Aktif" if record.is_active else "Nonaktif"
    return (
        "Profil Akun Anda:\n"
        f"- User ID: {record.user_id}\n"
        f"- Nama: {full_name}\n"
        f"- Username: {username}\n"
        f"- Role Efektif: {effective_role.value}\n"
        f"- Status: {status}\n"
        f"- Terdaftar (UTC): {record.registered_at}\n"
        f"- Interaksi: {record.interaction_count}"
    )


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Register or refresh user record and show role-aware inline menu."""
    if not update.effective_message or not update.effective_user:
        return

    settings = context.application.bot_data["settings"]
    repo = context.application.bot_data["repo"]
    tg_user = update.effective_user
    if tg_user.is_bot:
        return

    default_role = (
        Role.SUPERADMIN.value
        if tg_user.id in settings.superadmin_ids
        else Role.USER.value
    )
    record, is_new = repo.upsert_user(
        user_id=tg_user.id,
        username=tg_user.username,
        first_name=tg_user.first_name or "Pengguna",
        last_name=tg_user.last_name,
        default_role=default_role,
    )
    role = get_effective_role(tg_user.id, settings, repo)
    repo.record_audit(
        tg_user.id,
        "user_register" if is_new else "user_start",
        f"role={role.value}",
    )

    greeting = (
        f"Halo, {record.first_name}! Akun Anda telah terdaftar."
        if is_new
        else f"Selamat datang kembali, {record.first_name}!"
    )
    await update.effective_message.reply_text(
        f"{greeting}\nRole aktif: {role.value}\n\nPilih menu di bawah ini:",
        reply_markup=main_menu_keyboard(role),
    )


async def menu_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Display the interactive inline menu."""
    if not update.effective_message or not update.effective_user:
        return
    settings = context.application.bot_data["settings"]
    repo = context.application.bot_data["repo"]
    role = get_effective_role(update.effective_user.id, settings, repo)
    await update.effective_message.reply_text(
        f"Menu Utama (Role: {role.value}):",
        reply_markup=main_menu_keyboard(role),
    )


async def profile_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Display the caller's stored profile."""
    if not update.effective_message or not update.effective_user:
        return
    settings = context.application.bot_data["settings"]
    repo = context.application.bot_data["repo"]
    record = repo.get_user(update.effective_user.id)
    if record is None:
        await update.effective_message.reply_text(
            "Anda belum terdaftar. Jalankan /start terlebih dahulu."
        )
        return

    role = get_effective_role(update.effective_user.id, settings, repo)
    await update.effective_message.reply_text(format_profile_text(record, role))


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Display contextual command list based on user's role."""
    if not update.effective_message or not update.effective_user:
        return
    settings = context.application.bot_data["settings"]
    repo = context.application.bot_data["repo"]
    role = get_effective_role(update.effective_user.id, settings, repo)

    lines = [
        "Perintah Umum:",
        "/start - Registrasi akun dan tampilkan menu interaktif",
        "/menu - Buka menu tombol inline",
        "/profile - Lihat profil dan role Anda",
        "/help - Daftar perintah",
    ]
    if role != Role.USER:
        lines.extend(
            [
                "",
                f"Perintah Staf ({role.value}):",
                "/dashboard - Dashboard monitoring real-time",
                "/bstats - Statistik pengiriman broadcast",
                "/broadcast - Wizard broadcast teks, foto, video, dan dokumen",
                "/jobs - Daftar dan pembatalan job broadcast terjadwal",
                "/backup - Buat backup database terkompresi",
                "/admins - Daftar admin dan role",
                "/setrole <user_id> <role> - Ubah role admin (khusus superadmin)",
            ]
        )

    await update.effective_message.reply_text("\n".join(lines))


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
