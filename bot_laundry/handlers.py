"""Handlers for Laundry ordering wizard, static QRIS payment, WhatsApp handoff, and admin ops."""

import html
import logging

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatType, ParseMode
from telegram.error import BadRequest, TelegramError
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from config import Config
from database import LaundryDatabase, LaundryOrder
from qris_helper import get_qris_image_bytes
from ui import (
    admin_order_keyboard,
    build_wa_general_url,
    build_wa_order_url,
    delivery_keyboard,
    format_idr,
    format_order_card,
    home_inline_keyboard,
    main_reply_keyboard,
    order_action_keyboard,
    quantity_keyboard,
    services_keyboard,
)

logger = logging.getLogger("bot_laundry.handlers")

SELECT_SERVICE, SELECT_QTY, SELECT_DELIVERY, INPUT_ADDRESS = range(4)


def _services(context: ContextTypes.DEFAULT_TYPE) -> tuple[Config, LaundryDatabase]:
    return context.application.bot_data["config"], context.application.bot_data["db"]


def _is_admin(user_id: int, config: Config) -> bool:
    return user_id in config.admin_ids


async def _safe_edit(query, text: str, reply_markup=None) -> None:
    try:
        await query.edit_message_text(
            text=text, parse_mode=ParseMode.HTML, reply_markup=reply_markup
        )
    except BadRequest as exc:
        if "Message is not modified" not in str(exc):
            raise


async def _send_qris_photo(
    chat_target, config: Config, order: LaundryOrder | None = None
) -> None:
    img_bytes, is_demo = get_qris_image_bytes(config)
    demo_note = (
        "\n<b>Catatan:</b> Ini QRIS mode demo. Admin dapat menaruh gambar QRIS asli di "
        f"<code>{html.escape(str(config.qris_image_path.name))}</code> atau mengisi <code>QRIS_STRING</code> di .env."
        if is_demo
        else ""
    )

    if order is not None:
        caption = (
            f"<b>QRIS Static Pembayaran - {html.escape(config.laundry_name)}</b>\n"
            f"Merchant  : {html.escape(config.qris_merchant_name)}\n"
            f"Kode Order: <code>{html.escape(order.order_code)}</code>\n"
            f"Nominal   : <b>{format_idr(order.total_price)}</b>\n\n"
            "Scan QRIS di atas menggunakan e-wallet atau mobile banking, masukkan nominal persis "
            "sesuai total tagihan, lalu kirim foto bukti transfer di chat ini atau konfirmasi via WA Admin."
            f"{demo_note}"
        )
        kb = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        "Sudah Bayar (Konfirmasi)",
                        callback_data=f"ldr:paid:{order.order_code}",
                    )
                ],
                [
                    InlineKeyboardButton(
                        "Kirim Bukti / Order ke WA Admin",
                        url=build_wa_order_url(config, order),
                    )
                ],
            ]
        )
    else:
        caption = (
            f"<b>QRIS Static - {html.escape(config.laundry_name)}</b>\n"
            f"Merchant: {html.escape(config.qris_merchant_name)}\n\n"
            "Scan QRIS ini untuk melakukan pembayaran laundry sesuai total nota/order Anda. "
            "Setelah transfer, kirim foto bukti pembayaran di chat ini atau hubungi Admin via WhatsApp."
            f"{demo_note}"
        )
        kb = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        "Konfirmasi ke WhatsApp Admin",
                        url=build_wa_general_url(config, "Pelanggan"),
                    )
                ]
            ]
        )

    await chat_target.reply_photo(
        photo=img_bytes,
        caption=caption,
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


async def _notify_admins_new_order(
    context: ContextTypes.DEFAULT_TYPE, config: Config, order: LaundryOrder
) -> None:
    if not config.admin_ids:
        return
    text = (
        f"<b>Order Laundry Baru Masuk</b>\n\n{format_order_card(order)}"
    )
    for admin_id in config.admin_ids:
        try:
            await context.bot.send_message(
                chat_id=admin_id,
                text=text,
                parse_mode=ParseMode.HTML,
                reply_markup=admin_order_keyboard(order),
            )
        except TelegramError as exc:
            logger.warning("Gagal notif admin %s: %s", admin_id, exc)


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message or not update.effective_user:
        return

    config, _ = _services(context)
    name = update.effective_user.first_name or "Pelanggan"
    is_admin = _is_admin(update.effective_user.id, config)

    chat_type = (
        update.effective_message.chat.type
        if update.effective_message.chat
        else ChatType.PRIVATE
    )
    if chat_type == ChatType.PRIVATE:
        await update.effective_message.reply_text(
            f"Selamat datang di {config.laundry_name}. Menu cepat aktif di bawah.",
            reply_markup=main_reply_keyboard(is_admin),
        )

    home_text = (
        f"<b>{html.escape(config.laundry_name)}</b>\n"
        f"Halo, <b>{html.escape(name)}</b>! Mau cuci apa hari ini?\n\n"
        f"<blockquote>"
        f"Alamat : {html.escape(config.laundry_address)}\n"
        f"Jam Buka: {html.escape(config.laundry_hours)}\n"
        f"Bayar  : QRIS Static langsung di bot\n"
        f"Admin  : Terhubung langsung ke WhatsApp Admin"
        f"</blockquote>\n"
        "Pilih tombol di bawah untuk mulai pesan atau cek harga."
    )
    await update.effective_message.reply_text(
        home_text,
        parse_mode=ParseMode.HTML,
        reply_markup=home_inline_keyboard(config, name),
    )


async def harga_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    _, db = _services(context)
    services = db.list_services()
    lines = ["<b>Daftar Layanan &amp; Harga Laundry</b>", ""]
    for s in services:
        lines.append(
            f"<b>{html.escape(s.name)}</b> (<code>{html.escape(s.code)}</code>)\n"
            f"  Tarif: <b>{format_idr(s.price_per_unit)} / {html.escape(s.unit)}</b>\n"
            f"  <i>{html.escape(s.description)}</i>"
        )
    kb = InlineKeyboardMarkup(
        [[InlineKeyboardButton("Pesan Sekarang", callback_data="ldr:order_start")]]
    )
    await update.effective_message.reply_text(
        "\n".join(lines), parse_mode=ParseMode.HTML, reply_markup=kb
    )


async def qris_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    config, db = _services(context)
    order = None
    if context.args:
        order = db.get_order_by_code(context.args[0])
    elif context.user_data.get("last_order_code"):
        order = db.get_order_by_code(context.user_data["last_order_code"])

    await _send_qris_photo(update.effective_message, config, order=order)


async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message or not update.effective_user:
        return
    config, db = _services(context)

    if context.args:
        order = db.get_order_by_code(context.args[0])
        if not order:
            await update.effective_message.reply_text(
                f"Order <code>{html.escape(context.args[0])}</code> tidak ditemukan.",
                parse_mode=ParseMode.HTML,
            )
            return
        await update.effective_message.reply_text(
            format_order_card(order),
            parse_mode=ParseMode.HTML,
            reply_markup=order_action_keyboard(config, order),
        )
        return

    orders = db.list_user_orders(update.effective_user.id, limit=5)
    if not orders:
        await update.effective_message.reply_text(
            "Anda belum memiliki order laundry. Tekan <b>Pesan Laundry</b> untuk membuat pesanan baru.",
            parse_mode=ParseMode.HTML,
        )
        return

    lines = ["<b>Riwayat Order Laundry Anda</b>", ""]
    rows: list[list[InlineKeyboardButton]] = []
    for o in orders:
        lines.append(
            f"<code>{html.escape(o.order_code)}</code> | {html.escape(o.service_name)}\n"
            f"  Total: <b>{format_idr(o.total_price)}</b> | {html.escape(o.payment_status)} | {html.escape(o.order_status)}"
        )
        rows.append(
            [
                InlineKeyboardButton(
                    f"Detail & QRIS / WA ({o.order_code})",
                    callback_data=f"ldr:order_view:{o.order_code}",
                )
            ]
        )
    await update.effective_message.reply_text(
        "\n".join(lines),
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup(rows),
    )


async def wa_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message or not update.effective_user:
        return
    config, db = _services(context)
    name = update.effective_user.first_name or "Pelanggan"
    last_code = context.user_data.get("last_order_code")
    order = db.get_order_by_code(last_code) if last_code else None

    if order:
        url = build_wa_order_url(config, order)
        label = f"Teruskan Order {order.order_code} ke WA Admin"
        info = f"Klik tombol di bawah untuk meneruskan rincian order <code>{html.escape(order.order_code)}</code> ke WhatsApp Admin."
    else:
        url = build_wa_general_url(config, name)
        label = "Chat Admin via WhatsApp"
        info = f"Klik tombol di bawah untuk langsung chat Admin {html.escape(config.laundry_name)} di WhatsApp."

    await update.effective_message.reply_text(
        info,
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton(label, url=url)]]),
    )


async def admin_orders_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not update.effective_message or not update.effective_user:
        return
    config, db = _services(context)
    if not _is_admin(update.effective_user.id, config):
        await update.effective_message.reply_text("Akses ditolak. Khusus admin laundry.")
        return

    orders = db.list_recent_orders(limit=8)
    if not orders:
        await update.effective_message.reply_text("Belum ada order masuk.")
        return

    lines = ["<b>Daftar Order Terbaru (Admin)</b>", ""]
    rows: list[list[InlineKeyboardButton]] = []
    for o in orders:
        lines.append(
            f"<code>{html.escape(o.order_code)}</code> - <b>{html.escape(o.customer_name)}</b>\n"
            f"  {html.escape(o.service_name)} ({o.quantity:g} {o.unit}) = {format_idr(o.total_price)}\n"
            f"  Bayar: {html.escape(o.payment_status)} | Status: {html.escape(o.order_status)}"
        )
        rows.append(
            [
                InlineKeyboardButton(
                    f"Kelola {o.order_code}",
                    callback_data=f"ldr:adm_view:{o.order_code}",
                )
            ]
        )
    await update.effective_message.reply_text(
        "\n".join(lines),
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup(rows),
    )


async def order_entry(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    _, db = _services(context)
    services = db.list_services()
    context.user_data.pop("ldr_draft", None)

    prompt = (
        "<b>Buat Pesanan Laundry Baru</b>\n\n"
        "Langkah 1/4: Pilih layanan laundry yang Anda butuhkan:"
    )
    if update.callback_query:
        await update.callback_query.answer()
        await _safe_edit(
            update.callback_query, prompt, reply_markup=services_keyboard(services)
        )
    elif update.effective_message:
        await update.effective_message.reply_text(
            prompt, parse_mode=ParseMode.HTML, reply_markup=services_keyboard(services)
        )
    return SELECT_SERVICE


async def order_select_service(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    query = update.callback_query
    if not query:
        return SELECT_SERVICE
    await query.answer()

    _, db = _services(context)
    svc_code = query.data.split(":", 2)[2]
    svc = db.get_service(svc_code)
    if not svc:
        await query.edit_message_text("Layanan tidak ditemukan.")
        return ConversationHandler.END

    context.user_data["ldr_draft"] = {"service_code": svc.code}
    await _safe_edit(
        query,
        f"<b>Layanan dipilih:</b> {html.escape(svc.name)}\n"
        f"Tarif: <b>{format_idr(svc.price_per_unit)} / {html.escape(svc.unit)}</b>\n\n"
        f"Langkah 2/4: Pilih perkiraan jumlah ({html.escape(svc.unit)}) di tombol bawah, "
        f"atau ketik angkanya langsung (contoh: <code>3.5</code>):",
        reply_markup=quantity_keyboard(svc.unit),
    )
    return SELECT_QTY


async def _proceed_to_delivery(
    reply_fn, svc, qty: float, context: ContextTypes.DEFAULT_TYPE
) -> int:
    context.user_data["ldr_draft"]["quantity"] = qty
    est = int(round(svc.price_per_unit * qty))
    await reply_fn(
        f"<b>Jumlah:</b> {qty:g} {html.escape(svc.unit)}\n"
        f"<b>Estimasi Total:</b> {format_idr(est)}\n\n"
        "Langkah 3/4: Pilih metode penyerahan cucian:",
        parse_mode=ParseMode.HTML,
        reply_markup=delivery_keyboard(),
    )
    return SELECT_DELIVERY


async def order_select_qty_button(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    query = update.callback_query
    if not query:
        return SELECT_QTY
    await query.answer()

    _, db = _services(context)
    draft = context.user_data.get("ldr_draft")
    if not draft:
        await query.edit_message_text("Sesi pemesanan berakhir. Ketik /pesan ulang.")
        return ConversationHandler.END

    svc = db.get_service(draft["service_code"])
    qty = float(query.data.split(":", 2)[2])
    return await _proceed_to_delivery(query.edit_message_text, svc, qty, context)


async def order_input_qty_text(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    msg = update.effective_message
    if not msg or not msg.text:
        return SELECT_QTY

    _, db = _services(context)
    draft = context.user_data.get("ldr_draft")
    if not draft:
        await msg.reply_text("Sesi pemesanan berakhir. Ketik /pesan ulang.")
        return ConversationHandler.END

    try:
        qty = float(msg.text.strip().replace(",", "."))
        if qty <= 0 or qty > 500:
            raise ValueError
    except ValueError:
        await msg.reply_text("Masukkan angka jumlah yang valid (lebih dari 0), contoh: 3 atau 2.5.")
        return SELECT_QTY

    svc = db.get_service(draft["service_code"])
    return await _proceed_to_delivery(msg.reply_text, svc, qty, context)


async def order_select_delivery(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    query = update.callback_query
    if not query or not update.effective_user:
        return SELECT_DELIVERY
    await query.answer()

    mode = query.data.split(":", 2)[2]
    draft = context.user_data.get("ldr_draft")
    if not draft:
        await query.edit_message_text("Sesi pemesanan berakhir. Ketik /pesan ulang.")
        return ConversationHandler.END

    if mode == "pickup":
        draft["delivery_mode"] = "Antar-Jemput Kurir"
        await _safe_edit(
            query,
            "Langkah 4/4: Ketik <b>alamat penjemputan</b> lengkap Anda "
            "(boleh sertakan catatan khusus, mis. <i>ambil jam 4 sore</i>):",
        )
        return INPUT_ADDRESS

    draft["delivery_mode"] = "Drop-off ke Outlet"
    return await _finalize_order(
        query.edit_message_text, update.effective_user, context, address="-", notes=""
    )


async def order_input_address(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> int:
    msg = update.effective_message
    if not msg or not msg.text or not update.effective_user:
        return INPUT_ADDRESS

    address = msg.text.strip()
    if len(address) < 5:
        await msg.reply_text("Mohon isi alamat yang cukup jelas untuk kurir.")
        return INPUT_ADDRESS

    return await _finalize_order(
        msg.reply_text, update.effective_user, context, address=address, notes=""
    )


async def _finalize_order(
    reply_fn, user, context: ContextTypes.DEFAULT_TYPE, address: str, notes: str
) -> int:
    config, db = _services(context)
    draft = context.user_data.pop("ldr_draft", None)
    if not draft:
        await reply_fn("Draft pesanan tidak ditemukan. Ketik /pesan ulang.")
        return ConversationHandler.END

    svc = db.get_service(draft["service_code"])
    full_name = " ".join(p for p in (user.first_name, user.last_name) if p).strip() or "Pelanggan"
    order = db.create_order(
        user_id=user.id,
        username=user.username,
        customer_name=full_name,
        service=svc,
        quantity=float(draft["quantity"]),
        delivery_mode=str(draft["delivery_mode"]),
        address=address,
        notes=notes,
    )
    context.user_data["last_order_code"] = order.order_code

    await reply_fn(
        f"<b>Pesanan Berhasil Dibuat!</b>\n\n{format_order_card(order)}",
        parse_mode=ParseMode.HTML,
        reply_markup=order_action_keyboard(config, order),
    )
    await _notify_admins_new_order(context, config, order)
    return ConversationHandler.END


async def order_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.pop("ldr_draft", None)
    if update.callback_query:
        await update.callback_query.answer("Dibatalkan")
        await update.callback_query.edit_message_text("Pemesanan laundry dibatalkan.")
    elif update.effective_message:
        await update.effective_message.reply_text("Pemesanan laundry dibatalkan.")
    return ConversationHandler.END


async def payment_proof_photo_handler(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Handle payment proof screenshot/photo and forward to Telegram admins + WA shortcut."""
    msg = update.effective_message
    user = update.effective_user
    if not msg or not msg.photo or not user:
        return

    config, db = _services(context)
    last_code = context.user_data.get("last_order_code")
    order = db.get_order_by_code(last_code) if last_code else None
    if order is None:
        user_orders = db.list_user_orders(user.id, limit=1)
        order = user_orders[0] if user_orders else None

    if order is None:
        await msg.reply_text(
            "Bukti foto diterima, namun Anda belum memiliki order aktif. "
            "Buat order lewat /pesan atau hubungi Admin via /wa."
        )
        return

    updated = db.update_order_status(
        order.order_code, payment_status="Menunggu Verifikasi Bukti"
    )
    if updated is not None:
        order = updated

    file_id = msg.photo[-1].file_id
    for admin_id in config.admin_ids:
        try:
            await context.bot.send_photo(
                chat_id=admin_id,
                photo=file_id,
                caption=(
                    f"<b>Bukti Pembayaran QRIS</b>\n"
                    f"Order: <code>{html.escape(order.order_code)}</code>\n"
                    f"Pelanggan: {html.escape(order.customer_name)}\n"
                    f"Total: <b>{format_idr(order.total_price)}</b>"
                ),
                parse_mode=ParseMode.HTML,
                reply_markup=admin_order_keyboard(order),
            )
        except TelegramError as exc:
            logger.warning("Gagal meneruskan bukti bayar ke admin %s: %s", admin_id, exc)

    await msg.reply_text(
        f"<b>Bukti Pembayaran Diterima</b> untuk order <code>{html.escape(order.order_code)}</code>.\n"
        "Admin Telegram telah menerima bukti Anda. Anda juga bisa konfirmasi cepat ke WhatsApp Admin:",
        parse_mode=ParseMode.HTML,
        reply_markup=InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        "Konfirmasi ke WA Admin Sekarang",
                        url=build_wa_order_url(config, order),
                    )
                ]
            ]
        ),
    )


async def text_shortcut_router(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Handle persistent ReplyKeyboard labels and guide plain text messages."""
    msg = update.effective_message
    if not msg or not msg.text or not update.effective_user:
        return

    config, db = _services(context)
    text = msg.text.strip()

    if text == "Daftar Harga":
        await harga_command(update, context)
    elif text == "Cek Status Order":
        context.args = []
        await status_command(update, context)
    elif text == "Bayar QRIS":
        context.args = []
        await qris_command(update, context)
    elif text == "Hubungi WA Admin":
        await wa_command(update, context)
    elif text == "Info Outlet":
        await msg.reply_text(
            f"<b>Informasi Outlet {html.escape(config.laundry_name)}</b>\n"
            f"Alamat  : {html.escape(config.laundry_address)}\n"
            f"Jam Buka: {html.escape(config.laundry_hours)}\n"
            f"Admin WA: +{html.escape(config.admin_wa_number)}",
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "Chat Admin via WhatsApp",
                            url=build_wa_general_url(
                                config, update.effective_user.first_name or "Pelanggan"
                            ),
                        )
                    ]
                ]
            ),
        )
    elif text == "Order Masuk (Admin)":
        await admin_orders_command(update, context)
    else:
        await msg.reply_text(
            "Gunakan tombol menu di bawah atau perintah:\n"
            "<code>/pesan</code> - Buat order laundry\n"
            "<code>/harga</code> - Lihat tarif layanan\n"
            "<code>/qris</code> - Tampilkan QRIS Static\n"
            "<code>/status</code> - Cek status order\n"
            "<code>/wa</code> - Hubungi Admin WhatsApp",
            parse_mode=ParseMode.HTML,
            reply_markup=home_inline_keyboard(
                config, update.effective_user.first_name or "Pelanggan"
            ),
        )


async def callback_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not query or not update.effective_user:
        return

    config, db = _services(context)
    data = query.data or ""
    is_admin = _is_admin(update.effective_user.id, config)

    if data == "ldr:prices":
        await query.answer()
        services = db.list_services()
        lines = ["<b>Daftar Layanan &amp; Harga</b>", ""]
        for s in services:
            lines.append(
                f"<b>{html.escape(s.name)}</b> (<code>{html.escape(s.code)}</code>): "
                f"<b>{format_idr(s.price_per_unit)}/{html.escape(s.unit)}</b>"
            )
        await _safe_edit(
            query,
            "\n".join(lines),
            reply_markup=InlineKeyboardMarkup(
                [[InlineKeyboardButton("Pesan Laundry", callback_data="ldr:order_start")]]
            ),
        )
        return

    if data == "ldr:qris_general":
        await query.answer("Menampilkan QRIS Static...")
        await _send_qris_photo(query.message, config, order=None)
        return

    if data.startswith("ldr:qris_order:"):
        code = data.split(":", 2)[2]
        order = db.get_order_by_code(code)
        if not order:
            await query.answer("Order tidak ditemukan.", show_alert=True)
            return
        await query.answer("Mengirim QRIS untuk order...")
        await _send_qris_photo(query.message, config, order=order)
        return

    if data.startswith("ldr:paid:"):
        code = data.split(":", 2)[2]
        order = db.update_order_status(code, payment_status="Menunggu Verifikasi Pembayaran")
        if not order:
            await query.answer("Order tidak ditemukan.", show_alert=True)
            return
        await query.answer("Status pembayaran dicatat!")
        await _safe_edit(
            query,
            f"<b>Konfirmasi Bayar Dicatat!</b>\n\n{format_order_card(order)}",
            reply_markup=order_action_keyboard(config, order),
        )
        for admin_id in config.admin_ids:
            try:
                await context.bot.send_message(
                    chat_id=admin_id,
                    text=(
                        f"<b>Pelanggan Menekan 'Sudah Bayar'</b>\n"
                        f"Order: <code>{html.escape(order.order_code)}</code>\n"
                        f"Total: <b>{format_idr(order.total_price)}</b>"
                    ),
                    parse_mode=ParseMode.HTML,
                    reply_markup=admin_order_keyboard(order),
                )
            except TelegramError:
                pass
        return

    if data == "ldr:my_orders":
        await query.answer()
        orders = db.list_user_orders(update.effective_user.id, limit=5)
        if not orders:
            await _safe_edit(
                query,
                "Anda belum memiliki order laundry.",
                reply_markup=InlineKeyboardMarkup(
                    [[InlineKeyboardButton("Buat Order Baru", callback_data="ldr:order_start")]]
                ),
            )
            return
        lines = ["<b>Order Laundry Anda</b>", ""]
        rows = []
        for o in orders:
            lines.append(
                f"<code>{html.escape(o.order_code)}</code> | {format_idr(o.total_price)} | {html.escape(o.order_status)}"
            )
            rows.append(
                [
                    InlineKeyboardButton(
                        f"Buka {o.order_code}", callback_data=f"ldr:order_view:{o.order_code}"
                    )
                ]
            )
        await _safe_edit(query, "\n".join(lines), reply_markup=InlineKeyboardMarkup(rows))
        return

    if data.startswith("ldr:order_view:"):
        await query.answer()
        code = data.split(":", 2)[2]
        order = db.get_order_by_code(code)
        if not order:
            await query.answer("Order tidak ditemukan.", show_alert=True)
            return
        context.user_data["last_order_code"] = order.order_code
        await _safe_edit(
            query,
            format_order_card(order),
            reply_markup=order_action_keyboard(config, order),
        )
        return

    if data == "ldr:adm_list":
        if not is_admin:
            await query.answer("Khusus admin.", show_alert=True)
            return
        await query.answer()
        orders = db.list_recent_orders(limit=8)
        lines = ["<b>Daftar Order Terbaru (Admin)</b>", ""]
        rows = []
        for o in orders:
            lines.append(
                f"<code>{html.escape(o.order_code)}</code> - {html.escape(o.customer_name)} ({html.escape(o.order_status)})"
            )
            rows.append(
                [
                    InlineKeyboardButton(
                        f"Kelola {o.order_code}", callback_data=f"ldr:adm_view:{o.order_code}"
                    )
                ]
            )
        await _safe_edit(query, "\n".join(lines), reply_markup=InlineKeyboardMarkup(rows))
        return

    if data.startswith("ldr:adm_view:"):
        if not is_admin:
            await query.answer("Khusus admin.", show_alert=True)
            return
        await query.answer()
        code = data.split(":", 2)[2]
        order = db.get_order_by_code(code)
        if not order:
            await query.answer("Order tidak ditemukan.", show_alert=True)
            return
        await _safe_edit(
            query, format_order_card(order), reply_markup=admin_order_keyboard(order)
        )
        return

    if data.startswith("ldr:adm:"):
        if not is_admin:
            await query.answer("Khusus admin.", show_alert=True)
            return
        _, _, code, action = data.split(":", 3)
        status_map = {
            "pay_paid": (None, "Lunas"),
            "ord_wash": ("Sedang Dicuci", None),
            "ord_ready": ("Siap Diambil / Diantar", None),
            "ord_done": ("Selesai", None),
        }
        ord_st, pay_st = status_map.get(action, (None, None))
        updated = db.update_order_status(code, order_status=ord_st, payment_status=pay_st)
        if not updated:
            await query.answer("Order tidak ditemukan.", show_alert=True)
            return
        await query.answer("Status diperbarui!")
        await _safe_edit(
            query, format_order_card(updated), reply_markup=admin_order_keyboard(updated)
        )
        try:
            await context.bot.send_message(
                chat_id=updated.user_id,
                text=(
                    f"<b>Update Order {html.escape(updated.order_code)}</b>\n"
                    f"Status Bayar : <b>{html.escape(updated.payment_status)}</b>\n"
                    f"Status Cucian: <b>{html.escape(updated.order_status)}</b>"
                ),
                parse_mode=ParseMode.HTML,
                reply_markup=order_action_keyboard(config, updated),
            )
        except TelegramError:
            pass


def build_order_conversation() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[
            CommandHandler("pesan", order_entry),
            CallbackQueryHandler(order_entry, pattern=r"^ldr:order_start$"),
            MessageHandler(filters.Regex(r"^Pesan Laundry$"), order_entry),
        ],
        states={
            SELECT_SERVICE: [
                CallbackQueryHandler(order_select_service, pattern=r"^ldr:svc:")
            ],
            SELECT_QTY: [
                CallbackQueryHandler(order_select_qty_button, pattern=r"^ldr:qty:"),
                MessageHandler(filters.TEXT & ~filters.COMMAND, order_input_qty_text),
            ],
            SELECT_DELIVERY: [
                CallbackQueryHandler(
                    order_select_delivery, pattern=r"^ldr:deliv:(pickup|dropoff)$"
                )
            ],
            INPUT_ADDRESS: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, order_input_address)
            ],
        },
        fallbacks=[
            CommandHandler("cancel", order_cancel),
            CallbackQueryHandler(order_cancel, pattern=r"^ldr:cancel$"),
        ],
        allow_reentry=True,
    )


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.exception("Error saat memproses update laundry: %s", context.error)
    if isinstance(update, Update) and update.effective_message:
        try:
            await update.effective_message.reply_text(
                "Terjadi kendala saat memproses permintaan. Silakan ulangi atau hubungi Admin via /wa."
            )
        except TelegramError:
            pass


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
