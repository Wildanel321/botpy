"""Handlers for harvest yield recording, grading, plot lookup, and distribution."""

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
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from config import Config
from database import HarvestDatabase

logger = logging.getLogger("bot_harvest.handlers")

HARVEST_PLOT, HARVEST_KG, HARVEST_GRADE, HARVEST_MOISTURE = range(4)


def _svc(context: ContextTypes.DEFAULT_TYPE) -> tuple[Config, HarvestDatabase]:
    return context.application.bot_data["config"], context.application.bot_data["db"]


def _idr(v: int) -> str:
    return f"Rp {v:,.0f}".replace(",", ".")


def _reply_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        [
            [KeyboardButton("Catat Panen"), KeyboardButton("Rekap Hasil Panen")],
            [KeyboardButton("Daftar Lahan"), KeyboardButton("Panen Terbaru")],
            [KeyboardButton("Bantuan")],
        ],
        resize_keyboard=True,
        is_persistent=True,
    )


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    config, db = _svc(context)
    if (
        update.effective_message.chat
        and update.effective_message.chat.type == ChatType.PRIVATE
    ):
        await update.effective_message.reply_text(
            f"{config.cooperative_name} siap digunakan.", reply_markup=_reply_kb()
        )
    plots = db.list_plots()
    summary = db.get_summary()
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("Catat Hasil Panen", callback_data="panen:new"),
                InlineKeyboardButton("Rekapitulasi Panen", callback_data="panen:summary"),
            ],
            [InlineKeyboardButton("Daftar Blok Lahan", callback_data="panen:plots")],
        ]
    )
    await update.effective_message.reply_text(
        f"<b>{html.escape(config.cooperative_name)}</b>\n\n"
        f"<blockquote>"
        f"Blok Lahan Terdaftar : <b>{len(plots)}</b> blok\n"
        f"Total Terdistribusi  : <b>{summary['sold_kg']:g} kg</b>\n"
        f"Nilai Penjualan Panen: <b>{_idr(summary['revenue'])}</b>"
        f"</blockquote>\n"
        "Gunakan tombol di bawah atau ketik /help untuk daftar perintah.",
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    await update.effective_message.reply_text(
        "<b>Perintah Sistem Manajemen Hasil Panen:</b>\n"
        "<code>/start</code> - Beranda &amp; menu cepat\n"
        "<code>/lahan</code> - Lihat daftar blok lahan &amp; komoditas\n"
        "<code>/catat_panen</code> - Wizard input hasil panen (berat, grade, kadar air)\n"
        "<code>/rekap_panen</code> - Rekap total tonase, stok sisa, dan grade\n"
        "<code>/panen_terbaru</code> - Daftar batch panen terbaru\n"
        "<code>/distribusi &lt;KODE_PANEN&gt; &lt;KG&gt; &lt;HARGA_KG&gt; &lt;PEMBELI&gt;</code> - Catat pengiriman panen (Admin)",
        parse_mode=ParseMode.HTML,
    )


async def lahan_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    _, db = _svc(context)
    lines = ["<b>Daftar Blok Lahan Pertanian</b>", ""]
    for p in db.list_plots():
        lines.append(
            f"<code>{html.escape(p.code)}</code> <b>{html.escape(p.name)}</b>\n"
            f"  Komoditas: {html.escape(p.commodity)} | Luas: {p.area_ha:g} ha"
        )
    await update.effective_message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


async def rekap_panen_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not update.effective_message:
        return
    _, db = _svc(context)
    s = db.get_summary()
    lines = ["<b>Rekapitulasi Hasil Panen</b>", ""]
    if not s["by_commodity"]:
        lines.append("Belum ada data panen tercatat. Gunakan /catat_panen.")
    else:
        for row in s["by_commodity"]:
            lines.append(
                f"- <b>{html.escape(row['commodity'])}</b>: total <b>{row['total_kg']:g} kg</b> "
                f"(stok gudang: {row['stock_kg']:g} kg)"
            )
        lines.append("")
        lines.append("<b>Sebaran Mutu (Grade):</b>")
        for g, kg in s["by_grade"].items():
            lines.append(f"  - Grade {html.escape(g)}: {kg:g} kg")
        lines.append("")
        lines.append(
            f"Terdistribusi: <b>{s['sold_kg']:g} kg</b> | Nilai: <b>{_idr(s['revenue'])}</b>"
        )
    await update.effective_message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


async def panen_terbaru_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not update.effective_message:
        return
    _, db = _svc(context)
    recs = db.list_recent_harvests()
    if not recs:
        await update.effective_message.reply_text("Belum ada catatan panen.")
        return
    lines = ["<b>Batch Hasil Panen Terbaru</b>", ""]
    for r in recs:
        lines.append(
            f"<code>{html.escape(r.harvest_code)}</code> [{html.escape(r.plot_code)}] "
            f"<b>{html.escape(r.commodity)}</b>\n"
            f"  Panen: {r.gross_kg:g} kg | Sisa: <b>{r.remaining_kg:g} kg</b> | "
            f"Grade {html.escape(r.grade)} | KA {r.moisture_pct:g}%"
        )
    await update.effective_message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


async def distribusi_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not update.effective_message or not update.effective_user:
        return
    config, db = _svc(context)
    if config.admin_ids and update.effective_user.id not in config.admin_ids:
        await update.effective_message.reply_text("Akses ditolak. Khusus admin panen.")
        return
    if not context.args or len(context.args) < 4:
        await update.effective_message.reply_text(
            "Format: <code>/distribusi KODE_PANEN KG HARGA_PER_KG NAMA_PEMBELI</code>\n"
            "Contoh: <code>/distribusi PAN-20261127-0001 200 6500 Bulog Daerah</code>",
            parse_mode=ParseMode.HTML,
        )
        return
    hcode = context.args[0]
    try:
        qty = float(context.args[1])
        price = int(context.args[2])
    except ValueError:
        await update.effective_message.reply_text("KG dan HARGA_PER_KG harus angka.")
        return
    buyer = " ".join(context.args[3:]).strip()
    try:
        updated, total_val = db.distribute_harvest(
            hcode, buyer, qty, price, update.effective_user.id
        )
    except (LookupError, ValueError) as exc:
        await update.effective_message.reply_text(str(exc))
        return

    await update.effective_message.reply_text(
        f"<b>Distribusi Panen Tercatat</b>\n"
        f"Batch : <code>{html.escape(updated.harvest_code)}</code> ({html.escape(updated.commodity)})\n"
        f"Pembeli: {html.escape(buyer)}\n"
        f"Jumlah : {qty:g} kg x {_idr(price)} = <b>{_idr(total_val)}</b>\n"
        f"Sisa di gudang: <b>{updated.remaining_kg:g} kg</b>",
        parse_mode=ParseMode.HTML,
    )


async def harvest_entry(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    _, db = _svc(context)
    plots = db.list_plots()
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    f"{p.code} | {p.commodity} ({p.area_ha:g} ha)",
                    callback_data=f"panen:plot:{p.code}",
                )
            ]
            for p in plots
        ]
        + [[InlineKeyboardButton("Batal", callback_data="panen:abort")]]
    )
    prompt = "<b>Input Hasil Panen</b>\nLangkah 1/4: Pilih blok lahan:"
    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.message.reply_text(
            prompt, parse_mode=ParseMode.HTML, reply_markup=kb
        )
    elif update.effective_message:
        await update.effective_message.reply_text(
            prompt, parse_mode=ParseMode.HTML, reply_markup=kb
        )
    return HARVEST_PLOT


async def harvest_plot(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    q = update.callback_query
    await q.answer()
    context.user_data["pan_plot"] = q.data.split(":", 2)[2]
    await q.edit_message_text(
        "Langkah 2/4: Ketik jumlah berat hasil panen dalam <b>kg</b> (contoh: <code>850</code>):",
        parse_mode=ParseMode.HTML,
    )
    return HARVEST_KG


async def harvest_kg(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        kg = float(update.effective_message.text.strip().replace(",", "."))
        if kg <= 0:
            raise ValueError
    except ValueError:
        await update.effective_message.reply_text("Masukkan berat kg positif.")
        return HARVEST_KG
    context.user_data["pan_kg"] = kg
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("Grade A (Super)", callback_data="panen:grade:A"),
                InlineKeyboardButton("Grade B (Standar)", callback_data="panen:grade:B"),
                InlineKeyboardButton("Grade C (Sortir)", callback_data="panen:grade:C"),
            ]
        ]
    )
    await update.effective_message.reply_text(
        "Langkah 3/4: Pilih mutu / grade hasil panen:", reply_markup=kb
    )
    return HARVEST_GRADE


async def harvest_grade(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    q = update.callback_query
    await q.answer()
    context.user_data["pan_grade"] = q.data.split(":", 2)[2]
    await q.edit_message_text(
        "Langkah 4/4: Ketik perkiraan kadar air (%) (contoh: <code>14.5</code>, atau ketik <code>0</code> jika bukan biji-bijian):",
        parse_mode=ParseMode.HTML,
    )
    return HARVEST_MOISTURE


async def harvest_moisture(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not update.effective_user:
        return ConversationHandler.END
    try:
        ka = float(update.effective_message.text.strip().replace(",", "."))
        if ka < 0 or ka > 100:
            raise ValueError
    except ValueError:
        await update.effective_message.reply_text("Masukkan kadar air 0 - 100%.")
        return HARVEST_MOISTURE

    _, db = _svc(context)
    rec = db.record_harvest(
        plot_code=context.user_data.pop("pan_plot"),
        gross_kg=context.user_data.pop("pan_kg"),
        grade=context.user_data.pop("pan_grade"),
        moisture_pct=ka,
        recorder_id=update.effective_user.id,
    )
    await update.effective_message.reply_text(
        f"<b>Hasil Panen Berhasil Disimpan</b>\n"
        f"Kode Batch : <code>{html.escape(rec.harvest_code)}</code>\n"
        f"Blok / Komoditas: {html.escape(rec.plot_code)} ({html.escape(rec.commodity)})\n"
        f"Berat Panen: <b>{rec.gross_kg:g} kg</b> | Grade {html.escape(rec.grade)} | KA {rec.moisture_pct:g}%",
        parse_mode=ParseMode.HTML,
    )
    return ConversationHandler.END


async def abort_conv(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if update.callback_query:
        await update.callback_query.answer("Dibatalkan")
        await update.callback_query.edit_message_text("Input panen dibatalkan.")
    elif update.effective_message:
        await update.effective_message.reply_text("Input panen dibatalkan.")
    return ConversationHandler.END


async def callback_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    if not q:
        return
    await q.answer()
    fake_update = type("U", (), {"effective_message": q.message})()
    if q.data == "panen:summary":
        await rekap_panen_command(fake_update, context)
    elif q.data == "panen:plots":
        await lahan_command(fake_update, context)


async def text_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (update.effective_message.text or "").strip()
    if text == "Rekap Hasil Panen":
        await rekap_panen_command(update, context)
    elif text == "Daftar Lahan":
        await lahan_command(update, context)
    elif text == "Panen Terbaru":
        await panen_terbaru_command(update, context)
    else:
        await help_command(update, context)


def build_harvest_conversation() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[
            CommandHandler("catat_panen", harvest_entry),
            CallbackQueryHandler(harvest_entry, pattern=r"^panen:new$"),
            MessageHandler(filters.Regex(r"^Catat Panen$"), harvest_entry),
        ],
        states={
            HARVEST_PLOT: [CallbackQueryHandler(harvest_plot, pattern=r"^panen:plot:")],
            HARVEST_KG: [MessageHandler(filters.TEXT & ~filters.COMMAND, harvest_kg)],
            HARVEST_GRADE: [CallbackQueryHandler(harvest_grade, pattern=r"^panen:grade:")],
            HARVEST_MOISTURE: [MessageHandler(filters.TEXT & ~filters.COMMAND, harvest_moisture)],
        },
        fallbacks=[
            CommandHandler("cancel", abort_conv),
            CallbackQueryHandler(abort_conv, pattern=r"^panen:abort$"),
        ],
        allow_reentry=True,
    )


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.exception("Error bot_harvest_mgmt: %s", context.error)


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
