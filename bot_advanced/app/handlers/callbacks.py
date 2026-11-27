"""Inline callback query router for menus, dashboard actions, and job cancellation."""

import logging

from telegram import Update
from telegram.error import BadRequest
from telegram.ext import ContextTypes

from app.backup import create_backup
from app.handlers.admin import build_staff_summary
from app.handlers.broadcast import format_jobs_list
from app.handlers.dashboard import render_bstats_text, render_dashboard_text
from app.handlers.user import format_profile_text
from app.keyboards import dashboard_keyboard, jobs_keyboard
from app.security import get_effective_role, has_permission

logger = logging.getLogger("bot_advanced.handlers.callbacks")


async def _safe_edit(query, text: str, reply_markup=None) -> None:
    try:
        await query.edit_message_text(text=text, reply_markup=reply_markup)
    except BadRequest as exc:
        if "Message is not modified" not in str(exc):
            raise


async def callback_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not update.effective_user:
        return

    data = query.data or ""
    user_id = update.effective_user.id
    settings = context.application.bot_data["settings"]
    repo = context.application.bot_data["repo"]
    worker = context.application.bot_data["worker"]

    if data == "menu:profile":
        await query.answer()
        record = repo.get_user(user_id)
        if record is None:
            await query.message.reply_text("Jalankan /start terlebih dahulu.")
            return
        role = get_effective_role(user_id, settings, repo)
        await query.message.reply_text(format_profile_text(record, role))
        return

    if data.startswith("dash:"):
        if not has_permission(user_id, "dashboard.view", settings, repo):
            await query.answer("Izin dashboard.view diperlukan.", show_alert=True)
            return

        action = data.split(":", 1)[1]
        can_backup = has_permission(user_id, "backup.create", settings, repo)

        if action == "refresh":
            await query.answer("Dashboard diperbarui")
            await _safe_edit(
                query,
                render_dashboard_text(context),
                reply_markup=dashboard_keyboard(can_backup),
            )
        elif action == "queue":
            await query.answer()
            running = worker.current_job_id or "Tidak ada"
            text = (
                "Status Antrean Broadcast:\n"
                f"- Job sedang berjalan: {running}\n"
                f"- Menunggu di antrean: {worker.queue_depth()}\n"
                f"- Rate limit: {settings.rate_limit_per_sec} pesan/detik\n"
                f"- Maksimal retry: {settings.max_retries}"
            )
            await _safe_edit(query, text, reply_markup=dashboard_keyboard(can_backup))
        elif action == "bstats":
            await query.answer()
            await _safe_edit(
                query,
                render_bstats_text(repo),
                reply_markup=dashboard_keyboard(can_backup),
            )
        elif action == "backup":
            if not can_backup:
                await query.answer("Izin backup.create diperlukan.", show_alert=True)
                return
            await query.answer("Menjalankan backup...")
            try:
                res = create_backup(settings, repo)
                repo.record_audit(user_id, "backup_created", res.file_path.name)
                await query.message.reply_text(
                    f"Backup berhasil: {res.file_path.name} ({res.size_bytes} bytes)"
                )
            except Exception as exc:
                repo.record_audit(user_id, "backup_error", str(exc))
                await query.message.reply_text(f"Backup gagal: {exc}")
        return

    if data == "admin:list":
        if not has_permission(user_id, "users.view", settings, repo):
            await query.answer("Izin users.view diperlukan.", show_alert=True)
            return
        await query.answer()
        await query.message.reply_text(build_staff_summary(settings, repo))
        return

    if data == "jobs:list":
        if not has_permission(user_id, "broadcast.send", settings, repo):
            await query.answer("Izin broadcast.send diperlukan.", show_alert=True)
            return
        await query.answer("Daftar job dimuat")
        text, scheduled_ids = format_jobs_list(repo)
        await _safe_edit(query, text, reply_markup=jobs_keyboard(scheduled_ids))


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
        return

    if data.startswith("jobs:cancel:"):
        if not has_permission(user_id, "broadcast.schedule", settings, repo):
            await query.answer("Izin broadcast.schedule diperlukan.", show_alert=True)
            return
        job_id = int(data.split(":")[2])
        cancelled = repo.cancel_scheduled_job(job_id)
        if cancelled:
            repo.record_audit(user_id, "job_cancelled", f"job_id={job_id}")
            await query.answer(f"Job #{job_id} dibatalkan.")
        else:
            await query.answer(f"Job #{job_id} tidak dapat dibatalkan.", show_alert=True)
        text, scheduled_ids = format_jobs_list(repo)
        await _safe_edit(query, text, reply_markup=jobs_keyboard(scheduled_ids))


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
