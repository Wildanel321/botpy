"""Handlers for electronic inventory catalog, serial number tracking, warranty, and service list."""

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
from telegram.ext import ContextTypes

from config import Config
from database import ElecDatabase

logger = logging.getLogger("bot_elec_inventory.handlers")


def _svc(context: ContextTypes.DEFAULT_TYPE) -> tuple[Config, ElecDatabase]:
    return context.application.bot_data["config"], context.application.bot_data["db"]


def _idr(v: int) -> str:
    return f"Rp {v:,.0f}".replace(",", ".")


def _reply_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        [
            [KeyboardButton("Katalog Elektronik"), KeyboardButton("Stok Menipis")],
            [KeyboardButton("Unit Servis"), KeyboardButton("Bantuan")],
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
            f"{config.warehouse_name} aktif.", reply_markup=_reply_kb()
        )
    devs = db.list_devices()
    lows = db.list_devices(low_only=True)
    srv = db.list_serials_by_status("Servis")
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(f"Katalog ({len(devs)} SKU)", callback_data="elc:katalog"),
                InlineKeyboardButton(f"Menipis ({len(lows)})", callback_data="elc:low"),
            ],
            [InlineKeyboardButton(f"Unit Dalam Servis ({len(srv)})", callback_data="elc:servis")],
        ]
    )
    await update.effective_message.reply_text(
        f"<b>{html.escape(config.warehouse_name)}</b>\n\n"
        f"<blockquote>"
        f"Total SKU Elektronik : <b>{len(devs)}</b>\n"
        f"Stok Menipis         : <b>{len(lows)}</b> SKU\n"
        f"Sedang Servis        : <b>{len(srv)}</b> unit"
        f"</blockquote>\n"
        "Ketik <code>/cek_sn &lt;SERIAL_NUMBER&gt;</code> untuk melacak unit fisik &amp; garansi.",
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    await update.effective_message.reply_text(
        "<b>Perintah Inventory Barang Elektronik:</b>\n"
        "<code>/katalog</code> - Daftar SKU, stok, rak, dan garansi\n"
        "<code>/menipis</code> - SKU dengan stok &lt;= batas minimum\n"
        "<code>/cek_sn &lt;SERIAL&gt;</code> - Lacak nomor seri &amp; masa garansi\n"
        "<code>/servis</code> - Daftar unit yang sedang diperbaiki\n"
        "<code>/tambah_unit &lt;SKU&gt; &lt;SERIAL&gt;</code> - Registrasi unit masuk (Admin)\n"
        "<code>/keluar_unit &lt;SERIAL&gt; &lt;Terjual|Dipinjam|Servis|Tersedia&gt; &lt;Pemegang&gt;</code> (Admin)",
        parse_mode=ParseMode.HTML,
    )


async def katalog_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    _, db = _svc(context)
    lines = ["<b>Katalog Inventory Barang Elektronik</b>", ""]
    for d in db.list_devices():
        flag = " [MENIPIS]" if d.stock <= d.min_stock else ""
        lines.append(
            f"<code>{html.escape(d.sku)}</code> <b>{html.escape(d.name)}</b>{flag}\n"
            f"  Merek: {html.escape(d.brand)} | Stok: <b>{d.stock}</b> (min {d.min_stock}) | "
            f"Rak: {html.escape(d.location)} | Garansi {d.warranty_months} bln | {_idr(d.unit_price)}"
        )
    await update.effective_message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


async def menipis_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    _, db = _svc(context)
    lows = db.list_devices(low_only=True)
    if not lows:
        await update.effective_message.reply_text("Semua SKU elektronik aman di atas stok minimum.")
        return
    lines = ["<b>Peringatan Stok Elektronik Menipis</b>", ""]
    for d in lows:
        lines.append(
            f"- <code>{html.escape(d.sku)}</code> <b>{html.escape(d.name)}</b>: "
            f"<b>{d.stock}</b> (min {d.min_stock}) | {html.escape(d.location)}"
        )
    await update.effective_message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


async def cek_sn_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    _, db = _svc(context)
    if not context.args:
        await update.effective_message.reply_text(
            "Format: <code>/cek_sn SERIAL_NUMBER</code>\nContoh: <code>/cek_sn SN-LNV-2026-001</code>",
            parse_mode=ParseMode.HTML,
        )
        return
    sn = context.args[0]
    unit = db.get_serial(sn)
    if not unit:
        await update.effective_message.reply_text("Nomor seri tidak ditemukan.")
        return
    dev = db.get_device(unit.sku)
    dev_name = dev.name if dev else unit.sku
    await update.effective_message.reply_text(
        f"<b>Pelacakan Unit Elektronik</b>\n"
        f"Serial No : <code>{html.escape(unit.serial_no)}</code>\n"
        f"Perangkat : <b>{html.escape(dev_name)}</b> (<code>{html.escape(unit.sku)}</code>)\n"
        f"Status    : <b>{html.escape(unit.status)}</b>\n"
        f"Pemegang  : {html.escape(unit.holder)}\n"
        f"Garansi   : s/d {html.escape(unit.warranty_until)}\n"
        f"Update    : {html.escape(unit.updated_at)} UTC",
        parse_mode=ParseMode.HTML,
    )


async def servis_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    _, db = _svc(context)
    units = db.list_serials_by_status("Servis")
    if not units:
        await update.effective_message.reply_text("Tidak ada unit elektronik yang sedang servis.")
        return
    lines = ["<b>Daftar Unit Elektronik Dalam Servis</b>", ""]
    for u in units:
        lines.append(
            f"- <code>{html.escape(u.serial_no)}</code> ({html.escape(u.sku)}) | Teknisi/Lokasi: {html.escape(u.holder)}"
        )
    await update.effective_message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


async def tambah_unit_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not update.effective_message or not update.effective_user:
        return
    config, db = _svc(context)
    if config.admin_ids and update.effective_user.id not in config.admin_ids:
        await update.effective_message.reply_text("Akses ditolak. Khusus admin gudang.")
        return
    if not context.args or len(context.args) < 2:
        await update.effective_message.reply_text(
            "Format: <code>/tambah_unit SKU SERIAL_NUMBER</code>\nContoh: <code>/tambah_unit ELC-LPT-01 SN-LNV-2026-099</code>",
            parse_mode=ParseMode.HTML,
        )
        return
    try:
        dev, unit = db.add_unit(context.args[0], context.args[1], update.effective_user.id)
    except (LookupError, ValueError) as exc:
        await update.effective_message.reply_text(str(exc))
        return
    await update.effective_message.reply_text(
        f"Unit <code>{html.escape(unit.serial_no)}</code> ditambahkan ke <b>{html.escape(dev.name)}</b>.\n"
        f"Stok terbaru: <b>{dev.stock}</b> | Garansi s/d {unit.warranty_until}",
        parse_mode=ParseMode.HTML,
    )


async def keluar_unit_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not update.effective_message or not update.effective_user:
        return
    config, db = _svc(context)
    if config.admin_ids and update.effective_user.id not in config.admin_ids:
        await update.effective_message.reply_text("Akses ditolak.")
        return
    if not context.args or len(context.args) < 3:
        await update.effective_message.reply_text(
            "Format: <code>/keluar_unit SERIAL STATUS PEMEGANG</code>\n"
            "STATUS: <code>Terjual</code> | <code>Dipinjam</code> | <code>Servis</code> | <code>Tersedia</code>",
            parse_mode=ParseMode.HTML,
        )
        return
    sn = context.args[0]
    status = context.args[1].capitalize()
    if status not in ("Terjual", "Dipinjam", "Servis", "Tersedia"):
        await update.effective_message.reply_text("Status harus Terjual, Dipinjam, Servis, atau Tersedia.")
        return
    holder = " ".join(context.args[2:]).strip()
    try:
        dev, unit = db.update_unit_status(sn, status, holder, update.effective_user.id)
    except (LookupError, ValueError) as exc:
        await update.effective_message.reply_text(str(exc))
        return
    await update.effective_message.reply_text(
        f"Status <code>{html.escape(unit.serial_no)}</code> diubah ke <b>{html.escape(unit.status)}</b> ({html.escape(unit.holder)}).\n"
        f"Stok SKU {html.escape(dev.sku)}: <b>{dev.stock}</b>",
        parse_mode=ParseMode.HTML,
    )


async def callback_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    if not q:
        return
    await q.answer()
    fake = type("U", (), {"effective_message": q.message})()
    if q.data == "elc:katalog":
        await katalog_command(fake, context)
    elif q.data == "elc:low":
        await menipis_command(fake, context)
    elif q.data == "elc:servis":
        await servis_command(fake, context)


async def text_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    txt = (update.effective_message.text or "").strip()
    if txt == "Katalog Elektronik":
        await katalog_command(update, context)
    elif txt == "Stok Menipis":
        await menipis_command(update, context)
    elif txt == "Unit Servis":
        await servis_command(update, context)
    else:
        await help_command(update, context)


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.exception("Error bot_elec_inventory: %s", context.error)


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
