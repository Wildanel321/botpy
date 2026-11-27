"""Handlers for kiloan laundry registration, slot scheduling, and admin queue management."""

import html
import logging
from datetime import date, timedelta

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
from database import PACKAGES, SLOTS, KiloBooking, ScheduleDatabase

logger = logging.getLogger("bot_laundry_schedule.handlers")

REG_NAME, REG_PHONE, REG_ADDR = range(3)
BOOK_PKG, BOOK_DATE, BOOK_SLOT, BOOK_WEIGHT = range(4, 8)


def _svc(context: ContextTypes.DEFAULT_TYPE) -> tuple[Config, ScheduleDatabase]:
    return context.application.bot_data["config"], context.application.bot_data["db"]


def _idr(val: int) -> str:
    return f"Rp {val:,.0f}".replace(",", ".")


def _reply_kb(is_admin: bool) -> ReplyKeyboardMarkup:
    rows = [
        [KeyboardButton("Daftar Member"), KeyboardButton("Jadwalkan Cucian")],
        [KeyboardButton("Cek Slot Hari Ini"), KeyboardButton("Tiket Saya")],
        [KeyboardButton("Bantuan")],
    ]
    if is_admin:
        rows.append([KeyboardButton("Jadwal Admin")])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True, is_persistent=True)


def _format_booking(b: KiloBooking) -> str:
    return (
        f"<b>Tiket Penjadwalan Laundry Kiloan</b>\n"
        f"Kode      : <code>{html.escape(b.booking_code)}</code>\n"
        f"Pelanggan : {html.escape(b.customer_name)} ({html.escape(b.phone)})\n"
        f"Alamat    : {html.escape(b.address)}\n"
        f"Paket     : <b>{html.escape(b.package_name)}</b>\n"
        f"Berat     : {b.weight_kg:g} kg x {_idr(b.price_per_kg)}\n"
        f"Estimasi  : <b>{_idr(b.total_price)}</b>\n"
        f"Jadwal    : <b>{html.escape(b.schedule_date)}</b> | {html.escape(b.slot_label)}\n"
        f"<blockquote>Status: <b>{html.escape(b.status)}</b></blockquote>"
    )


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message or not update.effective_user:
        return
    config, db = _svc(context)
    is_admin = update.effective_user.id in config.admin_ids
    customer = db.get_customer(update.effective_user.id)

    if (
        update.effective_message.chat
        and update.effective_message.chat.type == ChatType.PRIVATE
    ):
        await update.effective_message.reply_text(
            f"Sistem Penjadwalan {config.laundry_name} aktif.",
            reply_markup=_reply_kb(is_admin),
        )

    status_reg = (
        f"Terdaftar sebagai <b>{html.escape(customer.full_name)}</b>"
        if customer
        else "Belum terdaftar (klik <b>Daftar Member</b> terlebih dahulu)"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("Daftar / Ubah Data", callback_data="lks:reg"),
                InlineKeyboardButton("Booking Jadwal", callback_data="lks:book"),
            ],
            [
                InlineKeyboardButton("Cek Slot Tersedia", callback_data="lks:slots"),
                InlineKeyboardButton("Tiket Saya", callback_data="lks:mytickets"),
            ],
        ]
    )
    await update.effective_message.reply_text(
        f"<b>{html.escape(config.laundry_name)}</b>\n"
        f"Status Akun: {status_reg}\n\n"
        f"<blockquote>Kapasitas per slot: <b>{config.daily_slot_capacity_kg:g} kg</b>\n"
        "Daftar sekali lewat /daftar, lalu pilih tanggal dan slot cuci lewat /booking.</blockquote>",
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    await update.effective_message.reply_text(
        "<b>Perintah Penjadwalan Laundry Kiloan:</b>\n"
        "<code>/start</code> - Beranda &amp; menu cepat\n"
        "<code>/daftar</code> - Pendaftaran pelanggan kiloan\n"
        "<code>/jadwal</code> - Cek kuota slot pagi/siang/sore\n"
        "<code>/booking</code> - Jadwalkan cucian kiloan\n"
        "<code>/tiket [kode]</code> - Lihat riwayat atau detail tiket\n"
        "<code>/admin_jadwal [YYYY-MM-DD]</code> - Rekap &amp; ubah status (Admin)",
        parse_mode=ParseMode.HTML,
    )


async def jadwal_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    config, db = _svc(context)
    today = date.today()
    lines = ["<b>Ketersediaan Slot Cuci Kiloan</b>", ""]
    for offset, label in ((0, "Hari Ini"), (1, "Besok")):
        d_str = (today + timedelta(days=offset)).isoformat()
        lines.append(f"<b>{label} ({d_str})</b>")
        for s_code, s_label in SLOTS:
            used = db.get_slot_used_kg(d_str, s_code)
            sisa = max(0.0, config.daily_slot_capacity_kg - used)
            lines.append(
                f"  - {s_label}: sisa <b>{sisa:g} kg</b> / {config.daily_slot_capacity_kg:g} kg"
            )
    kb = InlineKeyboardMarkup(
        [[InlineKeyboardButton("Booking Slot Sekarang", callback_data="lks:book")]]
    )
    await update.effective_message.reply_text(
        "\n".join(lines), parse_mode=ParseMode.HTML, reply_markup=kb
    )


async def tiket_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message or not update.effective_user:
        return
    _, db = _svc(context)
    if context.args:
        b = db.get_booking(context.args[0])
        if not b:
            await update.effective_message.reply_text("Kode booking tidak ditemukan.")
            return
        kb = (
            InlineKeyboardMarkup(
                [[InlineKeyboardButton("Batalkan Jadwal", callback_data=f"lks:cancel_bk:{b.booking_code}")]]
            )
            if b.status == "Terjadwal"
            else None
        )
        await update.effective_message.reply_text(
            _format_booking(b), parse_mode=ParseMode.HTML, reply_markup=kb
        )
        return

    items = db.list_user_bookings(update.effective_user.id)
    if not items:
        await update.effective_message.reply_text("Belum ada jadwal cucian Anda.")
        return
    lines = ["<b>Daftar Tiket Penjadwalan Anda</b>", ""]
    rows = []
    for b in items:
        lines.append(
            f"<code>{html.escape(b.booking_code)}</code> | {b.schedule_date} ({b.slot_label}) | "
            f"{b.weight_kg:g} kg | <b>{html.escape(b.status)}</b>"
        )
        if b.status == "Terjadwal":
            rows.append(
                [
                    InlineKeyboardButton(
                        f"Batalkan {b.booking_code}",
                        callback_data=f"lks:cancel_bk:{b.booking_code}",
                    )
                ]
            )
    await update.effective_message.reply_text(
        "\n".join(lines),
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup(rows) if rows else None,
    )


async def admin_jadwal_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not update.effective_message or not update.effective_user:
        return
    config, db = _svc(context)
    if update.effective_user.id not in config.admin_ids:
        await update.effective_message.reply_text("Akses ditolak. Khusus admin.")
        return

    target_date = (
        context.args[0].strip() if context.args else date.today().isoformat()
    )
    bookings = db.list_bookings_by_date(target_date)
    if not bookings:
        await update.effective_message.reply_text(
            f"Belum ada jadwal masuk pada tanggal {target_date}."
        )
        return

    lines = [f"<b>Antrean Jadwal Tanggal {html.escape(target_date)}</b>", ""]
    rows = []
    for b in bookings:
        lines.append(
            f"<code>{html.escape(b.booking_code)}</code> [{b.slot_code}] {html.escape(b.customer_name)} "
            f"({b.weight_kg:g} kg) - <b>{html.escape(b.status)}</b>"
        )
        if b.status not in ("Selesai", "Dibatalkan"):
            rows.append(
                [
                    InlineKeyboardButton(
                        f"Dicuci ({b.booking_code})",
                        callback_data=f"lks:adm:{b.booking_code}:Dicuci",
                    ),
                    InlineKeyboardButton(
                        f"Selesai ({b.booking_code})",
                        callback_data=f"lks:adm:{b.booking_code}:Selesai",
                    ),
                ]
            )
    await update.effective_message.reply_text(
        "\n".join(lines),
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup(rows) if rows else None,
    )


async def reg_entry(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    msg = (
        "<b>Pendaftaran Pelanggan Laundry Kiloan</b>\n\n"
        "Masukkan <b>Nama Lengkap</b> Anda:"
    )
    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.message.reply_text(msg, parse_mode=ParseMode.HTML)
    elif update.effective_message:
        await update.effective_message.reply_text(msg, parse_mode=ParseMode.HTML)
    return REG_NAME


async def reg_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data["reg_name"] = update.effective_message.text.strip()
    await update.effective_message.reply_text(
        "Masukkan <b>Nomor HP / WhatsApp</b> aktif:", parse_mode=ParseMode.HTML
    )
    return REG_PHONE


async def reg_phone(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data["reg_phone"] = update.effective_message.text.strip()
    await update.effective_message.reply_text(
        "Masukkan <b>Alamat Penjemputan / Domisili</b>:", parse_mode=ParseMode.HTML
    )
    return REG_ADDR


async def reg_addr(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not update.effective_user:
        return ConversationHandler.END
    _, db = _svc(context)
    c = db.upsert_customer(
        user_id=update.effective_user.id,
        full_name=context.user_data.pop("reg_name", "Pelanggan"),
        phone=context.user_data.pop("reg_phone", "-"),
        address=update.effective_message.text.strip(),
    )
    kb = InlineKeyboardMarkup(
        [[InlineKeyboardButton("Langsung Jadwalkan Cucian", callback_data="lks:book")]]
    )
    await update.effective_message.reply_text(
        f"<b>Pendaftaran Berhasil!</b>\n"
        f"Nama: {html.escape(c.full_name)}\nHP: {html.escape(c.phone)}\nAlamat: {html.escape(c.address)}",
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )
    return ConversationHandler.END


async def book_entry(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not update.effective_user:
        return ConversationHandler.END
    _, db = _svc(context)
    customer = db.get_customer(update.effective_user.id)
    if not customer:
        kb = InlineKeyboardMarkup(
            [[InlineKeyboardButton("Daftar Member Sekarang", callback_data="lks:reg")]]
        )
        text = "Anda belum terdaftar sebagai member laundry kiloan. Silakan daftar dahulu via /daftar."
        if update.callback_query:
            await update.callback_query.answer()
            await update.callback_query.message.reply_text(text, reply_markup=kb)
        elif update.effective_message:
            await update.effective_message.reply_text(text, reply_markup=kb)
        return ConversationHandler.END

    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    f"{name} ({_idr(price)}/kg)", callback_data=f"lks:pkg:{code}"
                )
            ]
            for code, (name, price) in PACKAGES.items()
        ]
        + [[InlineKeyboardButton("Batal", callback_data="lks:abort")]]
    )
    prompt = "<b>Penjadwalan Laundry Kiloan</b>\nLangkah 1/4: Pilih paket kiloan:"
    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.message.reply_text(
            prompt, parse_mode=ParseMode.HTML, reply_markup=kb
        )
    elif update.effective_message:
        await update.effective_message.reply_text(
            prompt, parse_mode=ParseMode.HTML, reply_markup=kb
        )
    return BOOK_PKG


async def book_pkg(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    q = update.callback_query
    await q.answer()
    pkg_code = q.data.split(":", 2)[2]
    context.user_data["bk_pkg"] = pkg_code

    today = date.today()
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    f"Hari Ini ({today.isoformat()})",
                    callback_data=f"lks:date:{today.isoformat()}",
                ),
                InlineKeyboardButton(
                    f"Besok ({(today + timedelta(days=1)).isoformat()})",
                    callback_data=f"lks:date:{(today + timedelta(days=1)).isoformat()}",
                ),
            ],
            [
                InlineKeyboardButton(
                    f"Lusa ({(today + timedelta(days=2)).isoformat()})",
                    callback_data=f"lks:date:{(today + timedelta(days=2)).isoformat()}",
                )
            ],
        ]
    )
    await q.edit_message_text(
        "Langkah 2/4: Pilih tanggal penjemputan/cuci:", reply_markup=kb
    )
    return BOOK_DATE


async def book_date(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    q = update.callback_query
    await q.answer()
    config, db = _svc(context)
    d_str = q.data.split(":", 2)[2]
    context.user_data["bk_date"] = d_str

    rows = []
    for s_code, s_label in SLOTS:
        used = db.get_slot_used_kg(d_str, s_code)
        sisa = max(0.0, config.daily_slot_capacity_kg - used)
        rows.append(
            [
                InlineKeyboardButton(
                    f"{s_label} (sisa {sisa:g} kg)",
                    callback_data=f"lks:slot:{s_code}",
                )
            ]
        )
    await q.edit_message_text(
        f"Langkah 3/4: Pilih slot waktu untuk <b>{html.escape(d_str)}</b>:",
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup(rows),
    )
    return BOOK_SLOT


async def book_slot(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    q = update.callback_query
    await q.answer()
    context.user_data["bk_slot"] = q.data.split(":", 2)[2]
    await q.edit_message_text(
        "Langkah 4/4: Ketik perkiraan berat cucian dalam <b>kg</b> (contoh: <code>4</code> atau <code>3.5</code>):",
        parse_mode=ParseMode.HTML,
    )
    return BOOK_WEIGHT


async def book_weight(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not update.effective_user:
        return ConversationHandler.END
    config, db = _svc(context)
    try:
        kg = float(update.effective_message.text.strip().replace(",", "."))
        if kg <= 0 or kg > 100:
            raise ValueError
    except ValueError:
        await update.effective_message.reply_text("Masukkan angka berat kg yang valid (0.5 - 100).")
        return BOOK_WEIGHT

    customer = db.get_customer(update.effective_user.id)
    try:
        booking = db.create_booking(
            customer=customer,
            package_code=context.user_data.pop("bk_pkg"),
            weight_kg=kg,
            schedule_date=context.user_data.pop("bk_date"),
            slot_code=context.user_data.pop("bk_slot"),
        )
    except ValueError as exc:
        await update.effective_message.reply_text(str(exc))
        return ConversationHandler.END

    await update.effective_message.reply_text(
        _format_booking(booking), parse_mode=ParseMode.HTML
    )
    for aid in config.admin_ids:
        try:
            await context.bot.send_message(
                chat_id=aid,
                text=f"<b>Jadwal Baru Masuk</b>\n\n{_format_booking(booking)}",
                parse_mode=ParseMode.HTML,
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

    if data == "lks:slots":
        await q.answer()
        await jadwal_command(
            type("U", (), {"effective_message": q.message})(), context
        )
    elif data == "lks:mytickets":
        await q.answer()
        await tiket_command(
            type(
                "U",
                (),
                {"effective_message": q.message, "effective_user": update.effective_user},
            )(),
            context,
        )
    elif data.startswith("lks:cancel_bk:"):
        code = data.split(":", 2)[2]
        b = db.get_booking(code)
        if not b or b.user_id != update.effective_user.id:
            await q.answer("Tidak ditemukan.", show_alert=True)
            return
        updated = db.update_status(code, "Dibatalkan")
        await q.answer("Jadwal dibatalkan")
        await q.edit_message_text(
            _format_booking(updated), parse_mode=ParseMode.HTML
        )
    elif data.startswith("lks:adm:"):
        if update.effective_user.id not in config.admin_ids:
            await q.answer("Khusus admin.", show_alert=True)
            return
        _, _, code, new_status = data.split(":", 3)
        updated = db.update_status(code, new_status)
        if not updated:
            await q.answer("Booking tidak ditemukan.", show_alert=True)
            return
        await q.answer(f"Status -> {new_status}")
        try:
            await context.bot.send_message(
                chat_id=updated.user_id,
                text=(
                    f"<b>Update Jadwal {html.escape(updated.booking_code)}</b>\n"
                    f"Status terbaru: <b>{html.escape(updated.status)}</b>"
                ),
                parse_mode=ParseMode.HTML,
            )
        except TelegramError:
            pass


async def text_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (update.effective_message.text or "").strip()
    if text == "Cek Slot Hari Ini":
        await jadwal_command(update, context)
    elif text == "Tiket Saya":
        context.args = []
        await tiket_command(update, context)
    elif text == "Bantuan":
        await help_command(update, context)
    elif text == "Jadwal Admin":
        context.args = []
        await admin_jadwal_command(update, context)
    else:
        await help_command(update, context)


def build_conversations() -> list[ConversationHandler]:
    reg_conv = ConversationHandler(
        entry_points=[
            CommandHandler("daftar", reg_entry),
            CallbackQueryHandler(reg_entry, pattern=r"^lks:reg$"),
            MessageHandler(filters.Regex(r"^Daftar Member$"), reg_entry),
        ],
        states={
            REG_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, reg_name)],
            REG_PHONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, reg_phone)],
            REG_ADDR: [MessageHandler(filters.TEXT & ~filters.COMMAND, reg_addr)],
        },
        fallbacks=[CommandHandler("cancel", abort_conv)],
        allow_reentry=True,
    )
    book_conv = ConversationHandler(
        entry_points=[
            CommandHandler("booking", book_entry),
            CallbackQueryHandler(book_entry, pattern=r"^lks:book$"),
            MessageHandler(filters.Regex(r"^Jadwalkan Cucian$"), book_entry),
        ],
        states={
            BOOK_PKG: [CallbackQueryHandler(book_pkg, pattern=r"^lks:pkg:")],
            BOOK_DATE: [CallbackQueryHandler(book_date, pattern=r"^lks:date:")],
            BOOK_SLOT: [CallbackQueryHandler(book_slot, pattern=r"^lks:slot:")],
            BOOK_WEIGHT: [MessageHandler(filters.TEXT & ~filters.COMMAND, book_weight)],
        },
        fallbacks=[
            CommandHandler("cancel", abort_conv),
            CallbackQueryHandler(abort_conv, pattern=r"^lks:abort$"),
        ],
        allow_reentry=True,
    )
    return [reg_conv, book_conv]


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.exception("Error bot_laundry_schedule: %s", context.error)


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
