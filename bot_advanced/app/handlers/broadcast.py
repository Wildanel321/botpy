"""Interactive broadcast wizard supporting text, photo, video, document, and scheduling."""

import logging

from telegram import Update
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from app.keyboards import (
    broadcast_audience_keyboard,
    broadcast_confirm_keyboard,
    broadcast_timing_keyboard,
    jobs_keyboard,
)
from app.scheduler import parse_schedule_input
from app.security import has_permission, require_permission

logger = logging.getLogger("bot_advanced.handlers.broadcast")

WAIT_CONTENT, WAIT_AUDIENCE, WAIT_TIMING, WAIT_SCHEDULE_TIME, WAIT_CONFIRM = range(5)


def format_jobs_list(repo) -> tuple[str, list[int]]:
    jobs = repo.list_recent_jobs(limit=8)
    if not jobs:
        return "Belum ada job broadcast yang tercatat.", []

    lines = ["Daftar Job Broadcast Terbaru:"]
    scheduled_ids: list[int] = []
    for job in jobs:
        sched = f" | Jadwal: {job.scheduled_at} UTC" if job.scheduled_at else ""
        lines.append(
            f"- #{job.id} [{job.status}] {job.media_type} ({job.audience}){sched} | "
            f"{job.sent_count}/{job.total_targets} terkirim"
        )
        if job.status == "scheduled":
            scheduled_ids.append(job.id)
    return "\n".join(lines), scheduled_ids


@require_permission("broadcast.send")
async def jobs_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    repo = context.application.bot_data["repo"]
    text, scheduled_ids = format_jobs_list(repo)
    await update.effective_message.reply_text(
        text, reply_markup=jobs_keyboard(scheduled_ids)
    )


@require_permission("broadcast.send")
async def bc_entry(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Start the interactive broadcast wizard via /broadcast or inline button."""
    prompt = (
        "Wizard Broadcast Profesional\n\n"
        "Kirim konten yang ingin di-broadcast sekarang.\n"
        "Jenis konten yang didukung:\n"
        "- Teks biasa\n"
        "- Foto (dengan atau tanpa caption)\n"
        "- Video (dengan atau tanpa caption)\n"
        "- Dokumen/PDF/ZIP (dengan atau tanpa caption)\n\n"
        "Ketik /cancel untuk membatalkan."
    )
    context.user_data.pop("bc_draft", None)

    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.message.reply_text(prompt)
    elif update.effective_message:
        await update.effective_message.reply_text(prompt)
    return WAIT_CONTENT


async def bc_receive_content(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    msg = update.effective_message
    if not msg:
        return WAIT_CONTENT

    draft: dict[str, str | None] = {}
    if msg.photo:
        draft["media_type"] = "photo"
        draft["file_id"] = msg.photo[-1].file_id
        draft["text_content"] = msg.caption or ""
    elif msg.video:
        draft["media_type"] = "video"
        draft["file_id"] = msg.video.file_id
        draft["text_content"] = msg.caption or ""
    elif msg.document:
        draft["media_type"] = "document"
        draft["file_id"] = msg.document.file_id
        draft["text_content"] = msg.caption or ""
    elif msg.text:
        draft["media_type"] = "text"
        draft["file_id"] = None
        draft["text_content"] = msg.text.strip()
    else:
        await msg.reply_text(
            "Jenis pesan belum didukung. Kirim teks, foto, video, atau dokumen."
        )
        return WAIT_CONTENT

    context.user_data["bc_draft"] = draft
    await msg.reply_text(
        f"Konten diterima (tipe: {draft['media_type']}).\nPilih target penerima:",
        reply_markup=broadcast_audience_keyboard(),
    )
    return WAIT_AUDIENCE


async def bc_select_audience(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    query = update.callback_query
    if not query or not update.effective_user:
        return WAIT_AUDIENCE
    await query.answer()

    audience = query.data.split(":", 1)[1]
    draft = context.user_data.get("bc_draft")
    if not draft:
        await query.edit_message_text("Sesi broadcast berakhir. Jalankan /broadcast ulang.")
        return ConversationHandler.END

    draft["audience"] = audience
    settings = context.application.bot_data["settings"]
    repo = context.application.bot_data["repo"]
    can_schedule = has_permission(
        update.effective_user.id, "broadcast.schedule", settings, repo
    )
    await query.edit_message_text(
        f"Target dipilih: {audience}.\nPilih waktu pengiriman:",
        reply_markup=broadcast_timing_keyboard(can_schedule),
    )
    return WAIT_TIMING


async def bc_select_timing(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    if not query:
        return WAIT_TIMING
    await query.answer()

    mode = query.data.split(":", 1)[1]
    draft = context.user_data.get("bc_draft")
    if not draft:
        await query.edit_message_text("Sesi broadcast berakhir. Jalankan /broadcast ulang.")
        return ConversationHandler.END

    if mode == "schedule":
        settings = context.application.bot_data["settings"]
        await query.edit_message_text(
            "Masukkan waktu jadwal pengiriman dalam format:\n"
            "YYYY-MM-DD HH:MM\n"
            f"Zona waktu aktif: {settings.timezone_name}\n"
            "Contoh: 2026-12-31 21:30"
        )
        return WAIT_SCHEDULE_TIME

    draft["scheduled_at"] = None
    return await _show_confirmation(query.edit_message_text, context)


async def bc_receive_schedule_time(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    msg = update.effective_message
    if not msg or not msg.text:
        return WAIT_SCHEDULE_TIME

    settings = context.application.bot_data["settings"]
    draft = context.user_data.get("bc_draft")
    if not draft:
        await msg.reply_text("Sesi broadcast berakhir. Jalankan /broadcast ulang.")
        return ConversationHandler.END

    try:
        dt_utc = parse_schedule_input(msg.text, settings.tz)
    except ValueError as exc:
        await msg.reply_text(
            f"Format atau waktu tidak valid: {exc}\nGunakan YYYY-MM-DD HH:MM."
        )
        return WAIT_SCHEDULE_TIME

    draft["scheduled_at"] = dt_utc.strftime("%Y-%m-%d %H:%M:%S")
    return await _show_confirmation(msg.reply_text, context)


async def _show_confirmation(reply_fn, context: ContextTypes.DEFAULT_TYPE) -> int:
    draft = context.user_data["bc_draft"]
    repo = context.application.bot_data["repo"]
    targets = repo.get_target_user_ids(str(draft["audience"]))
    schedule_label = (
        f"{draft['scheduled_at']} UTC"
        if draft.get("scheduled_at")
        else "Segera (via antrean)"
    )
    preview = (draft.get("text_content") or "(tanpa teks/caption)")[:160]
    summary = (
        "Konfirmasi Broadcast\n"
        f"- Tipe konten: {draft['media_type']}\n"
        f"- Target: {draft['audience']} ({len(targets)} penerima)\n"
        f"- Waktu kirim: {schedule_label}\n"
        f"- Cuplikan: {preview}"
    )
    await reply_fn(summary, reply_markup=broadcast_confirm_keyboard())
    return WAIT_CONFIRM


async def bc_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    if not query or not update.effective_user:
        return ConversationHandler.END
    await query.answer()

    draft = context.user_data.pop("bc_draft", None)
    if not draft:
        await query.edit_message_text("Draft tidak ditemukan.")
        return ConversationHandler.END

    repo = context.application.bot_data["repo"]
    worker = context.application.bot_data["worker"]
    scheduled_at = draft.get("scheduled_at")
    status = "scheduled" if scheduled_at else "queued"

    job = repo.create_broadcast_job(
        created_by=update.effective_user.id,
        media_type=str(draft["media_type"]),
        file_id=draft.get("file_id"),
        text_content=str(draft.get("text_content") or ""),
        audience=str(draft["audience"]),
        status=status,
        scheduled_at=scheduled_at,
    )
    repo.record_audit(
        update.effective_user.id,
        "broadcast_created",
        f"job_id={job.id}, status={status}, type={job.media_type}",
    )

    if status == "queued":
        pos = await worker.enqueue(job.id)
        await query.edit_message_text(
            f"Broadcast Job #{job.id} masuk ke antrean (posisi: {pos}).\n"
            "Laporan hasil akan dikirim otomatis setelah selesai."
        )
    else:
        await query.edit_message_text(
            f"Broadcast Job #{job.id} dijadwalkan untuk {scheduled_at} UTC.\n"
            "Gunakan /jobs untuk memantau atau membatalkan jadwal."
        )
    return ConversationHandler.END


async def bc_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.pop("bc_draft", None)
    if update.callback_query:
        await update.callback_query.answer("Dibatalkan")
        await update.callback_query.edit_message_text("Wizard broadcast dibatalkan.")
    elif update.effective_message:
        await update.effective_message.reply_text("Wizard broadcast dibatalkan.")
    return ConversationHandler.END


def build_broadcast_conversation() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[
            CommandHandler("broadcast", bc_entry),
            CallbackQueryHandler(bc_entry, pattern=r"^bc:start$"),
        ],
        states={
            WAIT_CONTENT: [
                MessageHandler(
                    (
                        filters.TEXT
                        | filters.PHOTO
                        | filters.VIDEO
                        | filters.Document.ALL
                    )
                    & ~filters.COMMAND,
                    bc_receive_content,
                )
            ],
            WAIT_AUDIENCE: [
                CallbackQueryHandler(bc_select_audience, pattern=r"^bc_aud:(all|admins)$")
            ],
            WAIT_TIMING: [
                CallbackQueryHandler(
                    bc_select_timing, pattern=r"^bc_time:(now|schedule)$"
                )
            ],
            WAIT_SCHEDULE_TIME: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, bc_receive_schedule_time)
            ],
            WAIT_CONFIRM: [
                CallbackQueryHandler(bc_confirm, pattern=r"^bc_confirm:go$")
            ],
        },
        fallbacks=[
            CommandHandler("cancel", bc_cancel),
            CallbackQueryHandler(bc_cancel, pattern=r"^bc_cancel$"),
        ],
        allow_reentry=True,
    )


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
