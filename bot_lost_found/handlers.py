"""Handlers for lost & found reporting, search, photo attachment, matching, and claims."""

import html
import logging

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    Update,
)
from telegram.constants import ChatType, ParseMode
from telegram.error import TelegramError
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from config import Config
from database import CATEGORIES, LostFoundDatabase, LostFoundReport

logger = logging.getLogger("bot_lost_found.handlers")

LF_CAT, LF_NAME, LF_LOC, LF_DESC, LF_CONTACT, LF_PHOTO = range(6)


def _svc(context: ContextTypes.DEFAULT_TYPE) -> tuple[Config, LostFoundDatabase]:
    return context.application.bot_data["config"], context.application.bot_data["db"]


def _reply_kb(is_admin: bool) -> ReplyKeyboardMarkup:
    rows = [
        [KeyboardButton("Lapor Barang Hilang"), KeyboardButton("Lapor Barang Temuan")],
        [KeyboardButton("Daftar Hilang"), KeyboardButton("Daftar Temuan")],
        [KeyboardButton("Bantuan")],
    ]
    if is_admin:
        rows.append([KeyboardButton("Kelola Laporan (Admin)")])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True, is_persistent=True)


def _format_report(r: LostFoundReport) -> str:
    return (
        f"<b>[{html.escape(r.report_type)}] {html.escape(r.item_name)}</b>\n"
        f"Kode     : <code>{html.escape(r.report_code)}</code>\n"
        f"Kategori : {html.escape(r.category)}\n"
        f"Lokasi   : {html.escape(r.location)}\n"
        f"Kontak   : {html.escape(r.contact)}\n"
        f"Status   : <b>{html.escape(r.status)}</b>\n"
        f"<blockquote>{html.escape(r.description)}</blockquote>"
    )


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message or not update.effective_user:
        return
    config, db = _svc(context)
    is_admin = update.effective_user.id in config.admin_ids
    if (
        update.effective_message.chat
        and update.effective_message.chat.type == ChatType.PRIVATE
    ):
        await update.effective_message.reply_text(
            f"{config.org_name} siap melayani.", reply_markup=_reply_kb(is_admin)
        )

    lost_cnt = len(db.search_reports(report_type="HILANG", limit=100))
    found_cnt = len(db.search_reports(report_type="TEMUAN", limit=100))
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("Lapor Hilang", callback_data="lf:new:HILANG"),
                InlineKeyboardButton("Lapor Temuan", callback_data="lf:new:TEMUAN"),
            ],
            [
                InlineKeyboardButton(f"Lihat Hilang ({lost_cnt})", callback_data="lf:list:HILANG"),
                InlineKeyboardButton(f"Lihat Temuan ({found_cnt})", callback_data="lf:list:TEMUAN"),
            ],
        ]
    )
    await update.effective_message.reply_text(
        f"<b>{html.escape(config.org_name)}</b>\n\n"
        f"<blockquote>Laporan Hilang: <b>{lost_cnt}</b> | Laporan Temuan: <b>{found_cnt}</b></blockquote>\n"
        "Gunakan tombol di bawah untuk melapor atau mencari barang.",
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    await update.effective_message.reply_text(
        "<b>Perintah Pelaporan Barang Hilang:</b>\n"
        "<code>/lapor_hilang</code> - Buat laporan kehilangan barang\n"
        "<code>/lapor_temuan</code> - Buat laporan penemuan barang\n"
        "<code>/cari_barang &lt;kata&gt;</code> - Cari laporan berdasarkan nama/lokasi\n"
        "<code>/klaim &lt;KODE&gt; &lt;ciri_bukti&gt;</code> - Ajukan klaim kepemilikan\n"
        "<code>/admin_laporan</code> - Kelola status laporan (Admin)",
        parse_mode=ParseMode.HTML,
    )


async def cari_barang_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not update.effective_message:
        return
    _, db = _svc(context)
    q = " ".join(context.args).strip() if context.args else ""
    items = db.search_reports(query=q, limit=8)
    if not items:
        await update.effective_message.reply_text("Tidak ada laporan yang cocok.")
        return
    lines = ["<b>Hasil Pencarian Laporan</b>", ""]
    rows = []
    for r in items:
        lines.append(
            f"<code>{html.escape(r.report_code)}</code> [{r.report_type}] <b>{html.escape(r.item_name)}</b> | "
            f"{html.escape(r.location)} ({html.escape(r.status)})"
        )
        rows.append(
            [InlineKeyboardButton(f"Detail {r.report_code}", callback_data=f"lf:view:{r.report_code}")]
        )
    await update.effective_message.reply_text(
        "\n".join(lines), parse_mode=ParseMode.HTML, reply_markup=InlineKeyboardMarkup(rows)
    )


async def klaim_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message or not update.effective_user:
        return
    config, db = _svc(context)
    if not context.args or len(context.args) < 2:
        await update.effective_message.reply_text(
            "Format: <code>/klaim KODE_LAPORAN ciri_ciri_kepemilikan</code>\n"
            "Contoh: <code>/klaim TMN-0001 casing hitam ada stiker kucing</code>",
            parse_mode=ParseMode.HTML,
        )
        return
    code = context.args[0]
    proof = " ".join(context.args[1:]).strip()
    rep = db.get_report(code)
    if not rep:
        await update.effective_message.reply_text("Kode laporan tidak ditemukan.")
        return
    db.add_claim(code, update.effective_user.id, proof)
    await update.effective_message.reply_text(
        f"Klaim untuk <code>{html.escape(rep.report_code)}</code> dicatat dan diteruskan ke admin/pelapor.",
        parse_mode=ParseMode.HTML,
    )
    for aid in config.admin_ids:
        try:
            await context.bot.send_message(
                chat_id=aid,
                text=(
                    f"<b>Klaim Baru untuk {html.escape(rep.report_code)}</b>\n"
                    f"Pengklaim ID: <code>{update.effective_user.id}</code>\n"
                    f"Ciri bukti: {html.escape(proof)}"
                ),
                parse_mode=ParseMode.HTML,
            )
        except TelegramError:
            pass


async def admin_laporan_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not update.effective_message or not update.effective_user:
        return
    config, db = _svc(context)
    if update.effective_user.id not in config.admin_ids:
        await update.effective_message.reply_text("Akses ditolak. Khusus admin.")
        return
    items = db.search_reports(limit=8)
    if not items:
        await update.effective_message.reply_text("Belum ada laporan.")
        return
    lines = ["<b>Daftar Laporan Terbaru (Admin)</b>", ""]
    rows = []
    for r in items:
        lines.append(
            f"<code>{html.escape(r.report_code)}</code> [{r.report_type}] {html.escape(r.item_name)} - <b>{html.escape(r.status)}</b>"
        )
        if r.status == "Terbuka":
            rows.append(
                [
                    InlineKeyboardButton(
                        f"Tandai Dikembalikan ({r.report_code})",
                        callback_data=f"lf:adm:{r.report_code}:Dikembalikan",
                    )
                ]
            )
    await update.effective_message.reply_text(
        "\n".join(lines),
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup(rows) if rows else None,
    )


async def report_entry(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    rtype = "HILANG"
    if update.callback_query:
        await update.callback_query.answer()
        rtype = update.callback_query.data.split(":", 2)[2]
    elif update.effective_message:
        txt = (update.effective_message.text or "").lower()
        if "temuan" in txt:
            rtype = "TEMUAN"
    context.user_data["lf_type"] = rtype

    kb = InlineKeyboardMarkup(
        [[InlineKeyboardButton(c, callback_data=f"lf:cat:{c}")] for c in CATEGORIES]
        + [[InlineKeyboardButton("Batal", callback_data="lf:abort")]]
    )
    prompt = f"<b>Formulir Lapor Barang {rtype}</b>\nLangkah 1/6: Pilih kategori barang:"
    target = update.callback_query.message if update.callback_query else update.effective_message
    await target.reply_text(prompt, parse_mode=ParseMode.HTML, reply_markup=kb)
    return LF_CAT


async def report_cat(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    q = update.callback_query
    await q.answer()
    context.user_data["lf_cat"] = q.data.split(":", 2)[2]
    await q.edit_message_text("Langkah 2/6: Ketik <b>nama barang</b> (contoh: Dompet Kulit Coklat):", parse_mode=ParseMode.HTML)
    return LF_NAME


async def report_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data["lf_name"] = update.effective_message.text.strip()
    await update.effective_message.reply_text("Langkah 3/6: Ketik <b>lokasi kejadian</b>:", parse_mode=ParseMode.HTML)
    return LF_LOC


async def report_loc(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data["lf_loc"] = update.effective_message.text.strip()
    await update.effective_message.reply_text("Langkah 4/6: Ketik <b>ciri-ciri/deskripsi singkat</b> barang:", parse_mode=ParseMode.HTML)
    return LF_DESC


async def report_desc(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data["lf_desc"] = update.effective_message.text.strip()
    await update.effective_message.reply_text("Langkah 5/6: Ketik <b>kontak yang bisa dihubungi</b> (No WA / @username):", parse_mode=ParseMode.HTML)
    return LF_CONTACT


async def report_contact(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data["lf_contact"] = update.effective_message.text.strip()
    await update.effective_message.reply_text(
        "Langkah 6/6: Kirim <b>foto barang</b> (jika ada), atau ketik <code>lewati</code> jika tidak ada foto:",
        parse_mode=ParseMode.HTML,
    )
    return LF_PHOTO


async def _save_report(update: Update, context: ContextTypes.DEFAULT_TYPE, photo_id: str | None) -> int:
    _, db = _svc(context)
    rep = db.create_report(
        report_type=context.user_data.pop("lf_type", "HILANG"),
        item_name=context.user_data.pop("lf_name"),
        category=context.user_data.pop("lf_cat"),
        location=context.user_data.pop("lf_loc"),
        description=context.user_data.pop("lf_desc"),
        contact=context.user_data.pop("lf_contact"),
        reporter_id=update.effective_user.id,
        photo_file_id=photo_id,
    )
    matches = db.find_opposite_matches(rep)
    match_text = ""
    if matches:
        match_lines = ["\n<b>Kemungkinan Kecocokan Ditemukan:</b>"]
        for m in matches:
            match_lines.append(
                f"- <code>{html.escape(m.report_code)}</code> [{m.report_type}] {html.escape(m.item_name)} ({html.escape(m.location)})"
            )
        match_text = "\n".join(match_lines)

    await update.effective_message.reply_text(
        f"<b>Laporan Berhasil Dicatat!</b>\n\n{_format_report(rep)}{match_text}",
        parse_mode=ParseMode.HTML,
    )
    return ConversationHandler.END


async def report_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    msg = update.effective_message
    if msg.photo:
        return await _save_report(update, context, msg.photo[-1].file_id)
    if msg.text and msg.text.strip().lower() in ("lewati", "skip", "-"):
        return await _save_report(update, context, None)
    await msg.reply_text("Kirim foto atau ketik <code>lewati</code>.", parse_mode=ParseMode.HTML)
    return LF_PHOTO


async def abort_conv(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if update.callback_query:
        await update.callback_query.answer("Dibatalkan")
        await update.callback_query.edit_message_text("Pelaporan dibatalkan.")
    elif update.effective_message:
        await update.effective_message.reply_text("Pelaporan dibatalkan.")
    return ConversationHandler.END


async def callback_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    if not q or not update.effective_user:
        return
    config, db = _svc(context)
    data = q.data or ""
    if data.startswith("lf:list:"):
        await q.answer()
        rtype = data.split(":", 2)[2]
        items = db.search_reports(report_type=rtype, limit=8)
        if not items:
            await q.message.reply_text(f"Belum ada laporan {rtype}.")
            return
        lines = [f"<b>Daftar Barang {rtype}</b>", ""]
        rows = []
        for r in items:
            lines.append(
                f"<code>{html.escape(r.report_code)}</code> <b>{html.escape(r.item_name)}</b> | {html.escape(r.location)} ({html.escape(r.status)})"
            )
            rows.append([InlineKeyboardButton(f"Detail {r.report_code}", callback_data=f"lf:view:{r.report_code}")])
        await q.message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML, reply_markup=InlineKeyboardMarkup(rows))
    elif data.startswith("lf:view:"):
        await q.answer()
        code = data.split(":", 2)[2]
        rep = db.get_report(code)
        if not rep:
            await q.answer("Tidak ditemukan.", show_alert=True)
            return
        if rep.photo_file_id:
            await q.message.reply_photo(
                photo=rep.photo_file_id, caption=_format_report(rep), parse_mode=ParseMode.HTML
            )
        else:
            await q.message.reply_text(_format_report(rep), parse_mode=ParseMode.HTML)
    elif data.startswith("lf:adm:"):
        if update.effective_user.id not in config.admin_ids:
            await q.answer("Khusus admin.", show_alert=True)
            return
        _, _, code, status = data.split(":", 3)
        updated = db.update_status(code, status)
        await q.answer(f"Status -> {status}")
        if updated:
            try:
                await context.bot.send_message(
                    chat_id=updated.reporter_id,
                    text=f"Laporan <code>{html.escape(updated.report_code)}</code> sekarang berstatus: <b>{html.escape(updated.status)}</b>.",
                    parse_mode=ParseMode.HTML,
                )
            except TelegramError:
                pass


async def text_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    txt = (update.effective_message.text or "").strip()
    if txt == "Daftar Hilang":
        context.args = []
        _, db = _svc(context)
        items = db.search_reports(report_type="HILANG", limit=8)
        lines = ["<b>Daftar Barang Hilang</b>", ""] + [
            f"<code>{r.report_code}</code> {html.escape(r.item_name)} | {html.escape(r.location)}"
            for r in items
        ]
        await update.effective_message.reply_text(
            "\n".join(lines) if items else "Belum ada laporan hilang.",
            parse_mode=ParseMode.HTML,
        )
    elif txt == "Daftar Temuan":
        _, db = _svc(context)
        items = db.search_reports(report_type="TEMUAN", limit=8)
        lines = ["<b>Daftar Barang Temuan</b>", ""] + [
            f"<code>{r.report_code}</code> {html.escape(r.item_name)} | {html.escape(r.location)}"
            for r in items
        ]
        await update.effective_message.reply_text(
            "\n".join(lines) if items else "Belum ada laporan temuan.",
            parse_mode=ParseMode.HTML,
        )
    elif txt == "Kelola Laporan (Admin)":
        await admin_laporan_command(update, context)
    else:
        await help_command(update, context)


def build_report_conversation() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[
            CommandHandler("lapor_hilang", report_entry),
            CommandHandler("lapor_temuan", report_entry),
            CallbackQueryHandler(report_entry, pattern=r"^lf:new:(HILANG|TEMUAN)$"),
            MessageHandler(filters.Regex(r"^Lapor Barang (Hilang|Temuan)$"), report_entry),
        ],
        states={
            LF_CAT: [CallbackQueryHandler(report_cat, pattern=r"^lf:cat:")],
            LF_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, report_name)],
            LF_LOC: [MessageHandler(filters.TEXT & ~filters.COMMAND, report_loc)],
            LF_DESC: [MessageHandler(filters.TEXT & ~filters.COMMAND, report_desc)],
            LF_CONTACT: [MessageHandler(filters.TEXT & ~filters.COMMAND, report_contact)],
            LF_PHOTO: [MessageHandler((filters.PHOTO | filters.TEXT) & ~filters.COMMAND, report_photo)],
        },
        fallbacks=[
            CommandHandler("cancel", abort_conv),
            CallbackQueryHandler(abort_conv, pattern=r"^lf:abort$"),
        ],
        allow_reentry=True,
    )


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.exception("Error bot_lost_found: %s", context.error)


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
