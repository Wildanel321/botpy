"""Handlers for Bank Sampah registration, waste deposit/pickup, balance, and eco stats."""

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
from database import WasteDatabase

logger = logging.getLogger("bot_waste_mgmt.handlers")

W_REG_NAME, W_REG_ADDR = range(2)
W_DEP_TYPE, W_DEP_KG, W_DEP_MODE = range(2, 5)


def _svc(context: ContextTypes.DEFAULT_TYPE) -> tuple[Config, WasteDatabase]:
    return context.application.bot_data["config"], context.application.bot_data["db"]


def _idr(v: int) -> str:
    return f"Rp {v:,.0f}".replace(",", ".")


def _reply_kb(is_admin: bool) -> ReplyKeyboardMarkup:
    rows = [
        [KeyboardButton("Daftar Warga"), KeyboardButton("Setor / Jemput Sampah")],
        [KeyboardButton("Harga Sampah"), KeyboardButton("Saldo & Poin")],
        [KeyboardButton("Statistik Lingkungan"), KeyboardButton("Bantuan")],
    ]
    if is_admin:
        rows.append([KeyboardButton("Antrean Timbang (Admin)")])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True, is_persistent=True)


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
            f"{config.facility_name} siap melayani.", reply_markup=_reply_kb(is_admin)
        )
    stats = db.get_eco_stats()
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("Daftar Nasabah", callback_data="smp:reg"),
                InlineKeyboardButton("Setor / Jemput", callback_data="smp:setor"),
            ],
            [
                InlineKeyboardButton("Harga per Kg", callback_data="smp:prices"),
                InlineKeyboardButton("Statistik Sampah", callback_data="smp:stats"),
            ],
        ]
    )
    await update.effective_message.reply_text(
        f"<b>{html.escape(config.facility_name)}</b>\n\n"
        f"<blockquote>"
        f"Warga Terdaftar : <b>{stats['member_count']}</b> nasabah\n"
        f"Sampah Terkelola: <b>{stats['total_kg']:g} kg</b>\n"
        f"Total Tabungan  : <b>{_idr(stats['total_rp'])}</b>"
        f"</blockquote>\n"
        "Pilah sampah dari rumah, setor lewat /setor, dan kumpulkan saldo tabungan serta poin.",
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    await update.effective_message.reply_text(
        "<b>Perintah Sistem Pengelolaan Sampah:</b>\n"
        "<code>/daftar_warga</code> - Daftar nasabah Bank Sampah\n"
        "<code>/harga_sampah</code> - Daftar kategori, harga/kg, dan poin/kg\n"
        "<code>/setor</code> - Ajukan setor langsung atau jemput petugas\n"
        "<code>/saldo</code> - Cek saldo Rp, poin, dan total kg terkelola\n"
        "<code>/statistik_sampah</code> - Statistik sampah terpilah\n"
        "<code>/admin_sampah</code> - Konfirmasi timbangan setoran (Petugas/Admin)",
        parse_mode=ParseMode.HTML,
    )


async def harga_sampah_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not update.effective_message:
        return
    _, db = _svc(context)
    lines = ["<b>Daftar Kategori &amp; Nilai Sampah Terpilah</b>", ""]
    for w in db.list_waste_types():
        lines.append(
            f"<code>{html.escape(w.code)}</code> <b>{html.escape(w.name)}</b>\n"
            f"  Nilai: <b>{_idr(w.price_per_kg)}/kg</b> | +{w.points_per_kg} poin/kg | Proses: {html.escape(w.treatment)}"
        )
    await update.effective_message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


async def saldo_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message or not update.effective_user:
        return
    _, db = _svc(context)
    m = db.get_member(update.effective_user.id)
    if not m:
        await update.effective_message.reply_text("Anda belum terdaftar. Jalankan /daftar_warga.")
        return
    await update.effective_message.reply_text(
        f"<b>Buku Tabungan Sampah</b>\n"
        f"Nama    : <b>{html.escape(m.full_name)}</b>\n"
        f"Alamat  : {html.escape(m.rt_address)}\n"
        f"<blockquote>"
        f"Saldo Tabungan: <b>{_idr(m.balance_rp)}</b>\n"
        f"Total Poin    : <b>{m.points}</b> poin\n"
        f"Total Terkelola: <b>{m.total_kg:g} kg</b>"
        f"</blockquote>",
        parse_mode=ParseMode.HTML,
    )


async def statistik_sampah_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not update.effective_message:
        return
    _, db = _svc(context)
    s = db.get_eco_stats()
    lines = [
        "<b>Statistik Pengelolaan Sampah Terpadu</b>",
        "",
        f"<blockquote>Setoran Selesai: <b>{s['completed_count']}</b> | Total Berat: <b>{s['total_kg']:g} kg</b></blockquote>",
    ]
    for row in s["by_type"]:
        lines.append(f"- {html.escape(row['waste_name'])}: <b>{row['kg']:g} kg</b>")
    await update.effective_message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


async def admin_sampah_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not update.effective_message or not update.effective_user:
        return
    config, db = _svc(context)
    if update.effective_user.id not in config.admin_ids:
        await update.effective_message.reply_text("Akses ditolak. Khusus petugas/admin.")
        return
    pend = db.list_pending_deposits()
    if not pend:
        await update.effective_message.reply_text("Tidak ada antrean setoran menunggu penimbangan.")
        return
    lines = ["<b>Antrean Penimbangan Sampah</b>", ""]
    rows = []
    for d in pend:
        lines.append(
            f"<code>{html.escape(d.deposit_code)}</code> {html.escape(d.member_name)} | "
            f"{html.escape(d.waste_name)} ({d.weight_kg:g} kg) | {html.escape(d.pickup_mode)}"
        )
        rows.append(
            [
                InlineKeyboardButton(
                    f"Konfirmasi Selesai ({d.deposit_code})",
                    callback_data=f"smp:adm_ok:{d.deposit_code}",
                )
            ]
        )
    await update.effective_message.reply_text(
        "\n".join(lines), parse_mode=ParseMode.HTML, reply_markup=InlineKeyboardMarkup(rows)
    )


async def reg_entry(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    msg = "<b>Pendaftaran Nasabah Bank Sampah</b>\nKetik <b>Nama Lengkap</b> Anda:"
    target = update.callback_query.message if update.callback_query else update.effective_message
    if update.callback_query:
        await update.callback_query.answer()
    await target.reply_text(msg, parse_mode=ParseMode.HTML)
    return W_REG_NAME


async def reg_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data["w_name"] = update.effective_message.text.strip()
    await update.effective_message.reply_text("Ketik <b>Alamat / RT-RW</b> Anda:", parse_mode=ParseMode.HTML)
    return W_REG_ADDR


async def reg_addr(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    _, db = _svc(context)
    m = db.upsert_member(
        update.effective_user.id,
        context.user_data.pop("w_name"),
        update.effective_message.text.strip(),
    )
    await update.effective_message.reply_text(
        f"Nasabah terdaftar: <b>{html.escape(m.full_name)}</b> ({html.escape(m.rt_address)}). Silakan /setor kapan saja.",
        parse_mode=ParseMode.HTML,
    )
    return ConversationHandler.END


async def setor_entry(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    _, db = _svc(context)
    if not db.get_member(update.effective_user.id):
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("Daftar Nasabah Dulu", callback_data="smp:reg")]])
        target = update.callback_query.message if update.callback_query else update.effective_message
        if update.callback_query:
            await update.callback_query.answer()
        await target.reply_text("Silakan daftar nasabah terlebih dahulu lewat /daftar_warga.", reply_markup=kb)
        return ConversationHandler.END

    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    f"{w.name} ({_idr(w.price_per_kg)}/kg)",
                    callback_data=f"smp:type:{w.code}",
                )
            ]
            for w in db.list_waste_types()
        ]
        + [[InlineKeyboardButton("Batal", callback_data="smp:abort")]]
    )
    target = update.callback_query.message if update.callback_query else update.effective_message
    if update.callback_query:
        await update.callback_query.answer()
    await target.reply_text(
        "<b>Pengajuan Setor / Jemput Sampah</b>\nLangkah 1/3: Pilih jenis sampah terpilah:",
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )
    return W_DEP_TYPE


async def setor_type(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    q = update.callback_query
    await q.answer()
    context.user_data["w_type"] = q.data.split(":", 2)[2]
    await q.edit_message_text(
        "Langkah 2/3: Ketik perkiraan berat sampah dalam <b>kg</b> (contoh: <code>2.5</code>):",
        parse_mode=ParseMode.HTML,
    )
    return W_DEP_KG


async def setor_kg(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        kg = float(update.effective_message.text.strip().replace(",", "."))
        if kg <= 0:
            raise ValueError
    except ValueError:
        await update.effective_message.reply_text("Masukkan berat kg positif.")
        return W_DEP_KG
    context.user_data["w_kg"] = kg
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("Antar ke Bank Sampah", callback_data="smp:mode:Antar Sendiri"),
                InlineKeyboardButton("Jemput Petugas", callback_data="smp:mode:Jemput Petugas"),
            ]
        ]
    )
    await update.effective_message.reply_text(
        "Langkah 3/3: Pilih metode penyerahan:", reply_markup=kb
    )
    return W_DEP_MODE


async def setor_mode(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    q = update.callback_query
    await q.answer()
    config, db = _svc(context)
    member = db.get_member(update.effective_user.id)
    dep = db.create_deposit(
        member=member,
        waste_code=context.user_data.pop("w_type"),
        weight_kg=context.user_data.pop("w_kg"),
        pickup_mode=q.data.split(":", 2)[2],
    )
    await q.edit_message_text(
        f"<b>Tiket Setoran Sampah Dibuat</b>\n"
        f"Kode     : <code>{html.escape(dep.deposit_code)}</code>\n"
        f"Jenis    : {html.escape(dep.waste_name)}\n"
        f"Perkiraan: {dep.weight_kg:g} kg (~<b>{_idr(dep.value_rp)}</b> | +{dep.points_earned} poin)\n"
        f"Metode   : {html.escape(dep.pickup_mode)}\n"
        f"Status   : <b>{html.escape(dep.status)}</b>",
        parse_mode=ParseMode.HTML,
    )
    for aid in config.admin_ids:
        try:
            await context.bot.send_message(
                chat_id=aid,
                text=(
                    f"<b>Setoran Baru {html.escape(dep.deposit_code)}</b>\n"
                    f"Warga: {html.escape(dep.member_name)} | {html.escape(dep.waste_name)} ({dep.weight_kg:g} kg)"
                ),
                parse_mode=ParseMode.HTML,
                reply_markup=InlineKeyboardMarkup(
                    [[InlineKeyboardButton("Konfirmasi Selesai", callback_data=f"smp:adm_ok:{dep.deposit_code}")]]
                ),
            )
        except TelegramError:
            pass
    return ConversationHandler.END


async def abort_conv(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if update.callback_query:
        await update.callback_query.answer("Dibatalkan")
        await update.callback_query.edit_message_text("Proses dibatalkan.")
    elif update.effective_message:
        await update.effective_message.reply_text("Proses dibatalkan.")
    return ConversationHandler.END


async def callback_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    if not q or not update.effective_user:
        return
    config, db = _svc(context)
    data = q.data or ""

    if data == "smp:prices":
        await q.answer()
        fake = type("U", (), {"effective_message": q.message})()
        await harga_sampah_command(fake, context)
    elif data == "smp:stats":
        await q.answer()
        fake = type("U", (), {"effective_message": q.message})()
        await statistik_sampah_command(fake, context)
    elif data.startswith("smp:adm_ok:"):
        if update.effective_user.id not in config.admin_ids:
            await q.answer("Khusus petugas/admin.", show_alert=True)
            return
        code = data.split(":", 2)[2]
        done = db.confirm_deposit(code)
        if not done:
            await q.answer("Setoran tidak ditemukan atau sudah selesai.", show_alert=True)
            return
        await q.answer("Setoran dikonfirmasi!")
        await q.edit_message_text(
            f"Setoran <code>{html.escape(done.deposit_code)}</code> selesai ditimbang "
            f"({done.weight_kg:g} kg = <b>{_idr(done.value_rp)}</b>, +{done.points_earned} poin).",
            parse_mode=ParseMode.HTML,
        )
        try:
            await context.bot.send_message(
                chat_id=done.user_id,
                text=(
                    f"<b>Setoran {html.escape(done.deposit_code)} Selesai!</b>\n"
                    f"Saldo Anda bertambah <b>{_idr(done.value_rp)}</b> dan +{done.points_earned} poin."
                ),
                parse_mode=ParseMode.HTML,
            )
        except TelegramError:
            pass


async def text_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    txt = (update.effective_message.text or "").strip()
    if txt == "Harga Sampah":
        await harga_sampah_command(update, context)
    elif txt == "Saldo & Poin":
        await saldo_command(update, context)
    elif txt == "Statistik Lingkungan":
        await statistik_sampah_command(update, context)
    elif txt == "Antrean Timbang (Admin)":
        await admin_sampah_command(update, context)
    else:
        await help_command(update, context)


def build_conversations() -> list[ConversationHandler]:
    reg_conv = ConversationHandler(
        entry_points=[
            CommandHandler("daftar_warga", reg_entry),
            CallbackQueryHandler(reg_entry, pattern=r"^smp:reg$"),
            MessageHandler(filters.Regex(r"^Daftar Warga$"), reg_entry),
        ],
        states={
            W_REG_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, reg_name)],
            W_REG_ADDR: [MessageHandler(filters.TEXT & ~filters.COMMAND, reg_addr)],
        },
        fallbacks=[CommandHandler("cancel", abort_conv)],
        allow_reentry=True,
    )
    setor_conv = ConversationHandler(
        entry_points=[
            CommandHandler("setor", setor_entry),
            CallbackQueryHandler(setor_entry, pattern=r"^smp:setor$"),
            MessageHandler(filters.Regex(r"^Setor / Jemput Sampah$"), setor_entry),
        ],
        states={
            W_DEP_TYPE: [CallbackQueryHandler(setor_type, pattern=r"^smp:type:")],
            W_DEP_KG: [MessageHandler(filters.TEXT & ~filters.COMMAND, setor_kg)],
            W_DEP_MODE: [CallbackQueryHandler(setor_mode, pattern=r"^smp:mode:")],
        },
        fallbacks=[
            CommandHandler("cancel", abort_conv),
            CallbackQueryHandler(abort_conv, pattern=r"^smp:abort$"),
        ],
        allow_reentry=True,
    )
    return [reg_conv, setor_conv]


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.exception("Error bot_waste_mgmt: %s", context.error)


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
