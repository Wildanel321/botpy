"""Monitoring dashboard, broadcast statistics, and backup handlers."""

import logging
import platform
import time

import telegram
from telegram import Update
from telegram.ext import ContextTypes

from app.backup import create_backup
from app.keyboards import dashboard_keyboard
from app.security import has_permission, require_permission

logger = logging.getLogger("bot_advanced.handlers.dashboard")


def _format_uptime(start_ts: float) -> str:
    elapsed = int(max(0, time.monotonic() - start_ts))
    hours, rem = divmod(elapsed, 3600)
    minutes, seconds = divmod(rem, 60)
    return f"{hours}j {minutes}m {seconds}d"


def render_dashboard_text(context: ContextTypes.DEFAULT_TYPE) -> str:
    settings = context.application.bot_data["settings"]
    repo = context.application.bot_data["repo"]
    worker = context.application.bot_data["worker"]
    started_at = context.application.bot_data["started_monotonic"]

    m = repo.get_dashboard_metrics()
    return (
        "Dashboard Monitoring Bot Profesional\n\n"
        "Sistem & Runtime:\n"
        f"- Uptime: {_format_uptime(started_at)}\n"
        f"- Python / PTB: {platform.python_version()} / {telegram.__version__}\n"
        f"- Database: {m['backend']} ({m['db_size_kb']} KB)\n"
        f"- Zona waktu: {settings.timezone_name}\n\n"
        "Pengguna & Staf:\n"
        f"- Total terdaftar: {m['total_users']}\n"
        f"- Aktif: {m['active_users']} | Nonaktif: {m['inactive_users']}\n"
        f"- Staf/Admin: {m['staff_count']}\n\n"
        "Antrean & Broadcast:\n"
        f"- Kedalaman antrean: {worker.queue_depth()}\n"
        f"- Job aktif/antre: {m['running_jobs']} | Terjadwal: {m['scheduled_jobs']}\n"
        f"- Terkirim: {m['total_sent']} | Gagal: {m['total_failed']} | Blokir: {m['total_blocked']}\n"
        f"- Retry: {m['total_retried']} | Success Rate: {m['success_rate']}%\n\n"
        "Keamanan & Backup:\n"
        f"- Event error/penolakan: {m['error_events']}\n"
        f"- Backup terakhir: {m['last_backup']}"
    )


def render_bstats_text(repo) -> str:
    m = repo.get_dashboard_metrics()
    recent = repo.list_recent_jobs(limit=5)
    lines = [
        "Statistik Pengiriman Broadcast",
        f"- Total job dibuat: {m['total_jobs']}",
        f"- Total terkirim: {m['total_sent']} | Gagal: {m['total_failed']}",
        f"- Diblokir user: {m['total_blocked']} | Total retry: {m['total_retried']}",
        f"- Tingkat keberhasilan: {m['success_rate']}%",
        "",
        "5 Job Terbaru:",
    ]
    if not recent:
        lines.append("- Belum ada riwayat broadcast.")
    for job in recent:
        lines.append(
            f"- #{job.id} [{job.status}] {job.media_type} -> {job.audience}: "
            f"{job.sent_count}/{job.total_targets} sukses, {job.failed_count} gagal"
        )
    return "\n".join(lines)


@require_permission("dashboard.view")
async def dashboard_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message or not update.effective_user:
        return
    settings = context.application.bot_data["settings"]
    repo = context.application.bot_data["repo"]
    can_backup = has_permission(
        update.effective_user.id, "backup.create", settings, repo
    )
    await update.effective_message.reply_text(
        render_dashboard_text(context),
        reply_markup=dashboard_keyboard(can_backup),
    )


@require_permission("dashboard.view")
async def bstats_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    repo = context.application.bot_data["repo"]
    await update.effective_message.reply_text(render_bstats_text(repo))


@require_permission("backup.create")
async def backup_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message or not update.effective_user:
        return
    settings = context.application.bot_data["settings"]
    repo = context.application.bot_data["repo"]
    try:
        result = create_backup(settings, repo)
    except Exception as exc:
        logger.exception("Backup gagal: %s", exc)
        repo.record_audit(update.effective_user.id, "backup_error", str(exc))
        await update.effective_message.reply_text(f"Backup gagal dijalankan: {exc}")
        return

    repo.record_audit(
        update.effective_user.id, "backup_created", result.file_path.name
    )
    await update.effective_message.reply_text(
        "Backup database berhasil dibuat.\n"
        f"- File: {result.file_path.name}\n"
        f"- Ukuran: {result.size_bytes} bytes\n"
        f"- Backend: {result.backend}\n"
        f"- SHA-256: {result.sha256[:16]}..."
    )


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
