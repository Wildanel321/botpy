"""Telegram UI builders, WhatsApp URL generators, and HTML formatters for Laundry Bot."""

import html
from urllib.parse import quote

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from config import Config
from database import LaundryOrder, LaundryService


def format_idr(amount: int) -> str:
    return f"Rp {amount:,.0f}".replace(",", ".")


def build_wa_order_url(config: Config, order: LaundryOrder) -> str:
    """Build a pre-filled wa.me link forwarding full order details to Admin WhatsApp."""
    uname = f"@{order.username}" if order.username else "-"
    lines = [
        f"Halo Admin {config.laundry_name}, saya ingin konfirmasi pesanan laundry:",
        f"- Kode Order: {order.order_code}",
        f"- Nama: {order.customer_name} ({uname})",
        f"- Layanan: {order.service_name}",
        f"- Jumlah: {order.quantity:g} {order.unit}",
        f"- Estimasi Total: {format_idr(order.total_price)}",
        f"- Metode: {order.delivery_mode}",
    ]
    if order.address:
        lines.append(f"- Alamat: {order.address}")
    if order.notes:
        lines.append(f"- Catatan: {order.notes}")
    lines.append(f"- Status Pembayaran: {order.payment_status}")
    lines.append("")
    lines.append("Mohon diproses ya Admin, terima kasih.")
    encoded = quote("\n".join(lines))
    return f"https://wa.me/{config.admin_wa_number}?text={encoded}"


def build_wa_general_url(config: Config, customer_name: str) -> str:
    msg = (
        f"Halo Admin {config.laundry_name}, saya {customer_name} "
        "ingin bertanya atau konsultasi layanan laundry."
    )
    return f"https://wa.me/{config.admin_wa_number}?text={quote(msg)}"


def main_reply_keyboard(is_admin: bool) -> ReplyKeyboardMarkup:
    rows = [
        [KeyboardButton("Pesan Laundry"), KeyboardButton("Daftar Harga")],
        [KeyboardButton("Cek Status Order"), KeyboardButton("Bayar QRIS")],
        [KeyboardButton("Hubungi WA Admin"), KeyboardButton("Info Outlet")],
    ]
    if is_admin:
        rows.append([KeyboardButton("Order Masuk (Admin)")])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True, is_persistent=True)


def home_inline_keyboard(config: Config, customer_name: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("Pesan Laundry Sekarang", callback_data="ldr:order_start"),
                InlineKeyboardButton("Lihat Daftar Harga", callback_data="ldr:prices"),
            ],
            [
                InlineKeyboardButton("Cek Order Saya", callback_data="ldr:my_orders"),
                InlineKeyboardButton("Tampilkan QRIS Static", callback_data="ldr:qris_general"),
            ],
            [
                InlineKeyboardButton(
                    "Chat Admin via WhatsApp",
                    url=build_wa_general_url(config, customer_name),
                )
            ],
        ]
    )


def services_keyboard(services: list[LaundryService]) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                f"{svc.name} ({format_idr(svc.price_per_unit)}/{svc.unit})",
                callback_data=f"ldr:svc:{svc.code}",
            )
        ]
        for svc in services
    ]
    rows.append([InlineKeyboardButton("Batal", callback_data="ldr:cancel")])
    return InlineKeyboardMarkup(rows)


def quantity_keyboard(unit: str) -> InlineKeyboardMarkup:
    presets = [1, 2, 3, 5, 8] if unit == "kg" else [1, 2, 3, 4]
    row = [
        InlineKeyboardButton(f"{q} {unit}", callback_data=f"ldr:qty:{q}")
        for q in presets
    ]
    return InlineKeyboardMarkup(
        [
            row,
            [InlineKeyboardButton("Batal", callback_data="ldr:cancel")],
        ]
    )


def delivery_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("Antar-Jemput Kurir", callback_data="ldr:deliv:pickup"),
                InlineKeyboardButton("Drop-off ke Outlet", callback_data="ldr:deliv:dropoff"),
            ],
            [InlineKeyboardButton("Batal", callback_data="ldr:cancel")],
        ]
    )


def order_action_keyboard(config: Config, order: LaundryOrder) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [
        [
            InlineKeyboardButton(
                "Keluarin QRIS Static", callback_data=f"ldr:qris_order:{order.order_code}"
            ),
            InlineKeyboardButton(
                "Sudah Bayar (Konfirmasi)", callback_data=f"ldr:paid:{order.order_code}"
            ),
        ],
        [
            InlineKeyboardButton(
                "Teruskan Order ke WA Admin",
                url=build_wa_order_url(config, order),
            )
        ],
        [InlineKeyboardButton("Order Saya Lainnya", callback_data="ldr:my_orders")],
    ]
    return InlineKeyboardMarkup(rows)


def admin_order_keyboard(order: LaundryOrder) -> InlineKeyboardMarkup:
    code = order.order_code
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("Tandai Lunas", callback_data=f"ldr:adm:{code}:pay_paid"),
                InlineKeyboardButton("Dicuci", callback_data=f"ldr:adm:{code}:ord_wash"),
            ],
            [
                InlineKeyboardButton("Siap Ambil/Antar", callback_data=f"ldr:adm:{code}:ord_ready"),
                InlineKeyboardButton("Selesai", callback_data=f"ldr:adm:{code}:ord_done"),
            ],
            [InlineKeyboardButton("Daftar Order Admin", callback_data="ldr:adm_list")],
        ]
    )


def format_order_card(order: LaundryOrder) -> str:
    addr_line = f"\nAlamat     : {html.escape(order.address)}" if order.address else ""
    notes_line = f"\nCatatan    : {html.escape(order.notes)}" if order.notes else ""
    return (
        f"<b>Detail Order Laundry</b>\n"
        f"Kode Order : <code>{html.escape(order.order_code)}</code>\n"
        f"Pelanggan  : {html.escape(order.customer_name)}\n"
        f"Layanan    : <b>{html.escape(order.service_name)}</b>\n"
        f"Jumlah     : {order.quantity:g} {html.escape(order.unit)} x {format_idr(order.unit_price)}\n"
        f"Total Bayar: <b>{format_idr(order.total_price)}</b>\n"
        f"Metode     : {html.escape(order.delivery_mode)}"
        f"{addr_line}{notes_line}\n\n"
        f"<blockquote>"
        f"Status Bayar : <b>{html.escape(order.payment_status)}</b>\n"
        f"Status Cucian: <b>{html.escape(order.order_status)}</b>"
        f"</blockquote>\n"
        f"<i>Tips: Kirim foto bukti transfer QRIS di chat ini atau klik tombol WA Admin di bawah.</i>"
    )


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
