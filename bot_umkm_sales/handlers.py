"""Handlers for UMKM sales recording, product catalog, and profit recapitulation."""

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
from database import SalesDatabase

logger = logging.getLogger("bot_umkm_sales.handlers")

SALE_SKU, SALE_QTY, SALE_PAY = range(3)


def _svc(context: ContextTypes.DEFAULT_TYPE) -> tuple[Config, SalesDatabase]:
    return context.application.bot_data["config"], context.application.bot_data["db"]


def _idr(val: int) -> str:
    return f"Rp {val:,.0f}".replace(",", ".")


def _reply_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        [
            [KeyboardButton("Catat Penjualan"), KeyboardButton("Rekap Penjualan")],
            [KeyboardButton("Katalog Produk"), KeyboardButton("Riwayat Transaksi")],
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
            f"Kasir & Rekap {config.store_name} aktif.", reply_markup=_reply_kb()
        )
    recap = db.get_recap(days=1)
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("Catat Penjualan Baru", callback_data="umkm:sell"),
                InlineKeyboardButton("Rekap Hari Ini", callback_data="umkm:recap:1"),
            ],
            [
                InlineKeyboardButton("Rekap 7 Hari", callback_data="umkm:recap:7"),
                InlineKeyboardButton("Rekap 30 Hari", callback_data="umkm:recap:30"),
            ],
        ]
    )
    await update.effective_message.reply_text(
        f"<b>{html.escape(config.store_name)}</b>\n\n"
        f"<blockquote>"
        f"Transaksi Hari Ini: <b>{recap['trx_count']}</b> trx ({recap['unit_sold']} pcs)\n"
        f"Omzet Hari Ini    : <b>{_idr(recap['revenue'])}</b>\n"
        f"Laba Bersih       : <b>{_idr(recap['profit'])}</b>"
        f"</blockquote>",
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    await update.effective_message.reply_text(
        "<b>Perintah Rekapitulasi Penjualan UMKM:</b>\n"
        "<code>/jual</code> - Wizard catat transaksi penjualan\n"
        "<code>/produk</code> - Lihat katalog produk, harga, dan stok\n"
        "<code>/rekap [1|7|30]</code> - Rekap omzet, laba, metode bayar, dan produk terlaris\n"
        "<code>/riwayat</code> - 8 transaksi terakhir\n"
        "<code>/tambah_produk SKU | Nama | Kategori | HPP | Jual | Stok</code> (Admin)\n"
        "<code>/void &lt;TRX_CODE&gt;</code> - Batalkan transaksi &amp; kembalikan stok (Admin)",
        parse_mode=ParseMode.HTML,
    )


async def produk_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    _, db = _svc(context)
    lines = ["<b>Katalog Produk UMKM</b>", ""]
    for p in db.list_products():
        margin = p.sell_price - p.cost_price
        lines.append(
            f"<code>{html.escape(p.sku)}</code> <b>{html.escape(p.name)}</b> [{html.escape(p.category)}]\n"
            f"  Jual: <b>{_idr(p.sell_price)}</b> (Margin {_idr(margin)}) | Stok: <b>{p.stock}</b>"
        )
    await update.effective_message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


def _format_recap_html(db: SalesDatabase, days: int) -> str:
    r = db.get_recap(days=days)
    label = "Hari Ini" if days == 1 else f"{days} Hari Terakhir"
    lines = [
        f"<b>Rekapitulasi Penjualan ({label})</b>",
        "",
        f"<blockquote>"
        f"Total Transaksi : <b>{r['trx_count']}</b> transaksi\n"
        f"Total Unit      : <b>{r['unit_sold']}</b> pcs\n"
        f"Total Omzet     : <b>{_idr(r['revenue'])}</b>\n"
        f"Estimasi Laba   : <b>{_idr(r['profit'])}</b>"
        f"</blockquote>",
    ]
    if r["by_payment"]:
        lines.append("\n<b>Per Metode Pembayaran:</b>")
        for p in r["by_payment"]:
            lines.append(f"- {html.escape(p['payment_method'])}: <b>{_idr(int(p['rev']))}</b>")
    if r["top_products"]:
        lines.append("\n<b>Produk Terlaris:</b>")
        for idx, tp in enumerate(r["top_products"], start=1):
            lines.append(
                f"{idx}. {html.escape(tp['product_name'])} ({tp['qty_sum']} pcs | {_idr(int(tp['rev_sum']))})"
            )
    return "\n".join(lines)


async def rekap_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    _, db = _svc(context)
    days = 1
    if context.args and context.args[0].isdigit():
        days = max(1, min(365, int(context.args[0])))
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("Harian (1H)", callback_data="umkm:recap:1"),
                InlineKeyboardButton("Mingguan (7H)", callback_data="umkm:recap:7"),
                InlineKeyboardButton("Bulanan (30H)", callback_data="umkm:recap:30"),
            ]
        ]
    )
    await update.effective_message.reply_text(
        _format_recap_html(db, days), parse_mode=ParseMode.HTML, reply_markup=kb
    )


async def riwayat_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    _, db = _svc(context)
    sales = db.list_recent_sales()
    if not sales:
        await update.effective_message.reply_text("Belum ada transaksi.")
        return
    lines = ["<b>Riwayat Transaksi Terbaru</b>", ""]
    for s in sales:
        tag = " [VOID]" if s.is_voided else ""
        lines.append(
            f"<code>{html.escape(s.trx_code)}</code>{tag} {html.escape(s.product_name)} x{s.qty}\n"
            f"  Omzet: <b>{_idr(s.revenue)}</b> | Laba: {_idr(s.profit)} | {html.escape(s.payment_method)}"
        )
    await update.effective_message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


async def tambah_produk_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not update.effective_message or not update.effective_user:
        return
    config, db = _svc(context)
    if config.admin_ids and update.effective_user.id not in config.admin_ids:
        await update.effective_message.reply_text("Akses ditolak. Khusus admin.")
        return
    raw = " ".join(context.args).strip() if context.args else ""
    parts = [p.strip() for p in raw.split("|")]
    if len(parts) != 6:
        await update.effective_message.reply_text(
            "Format: <code>/tambah_produk SKU | Nama | Kategori | HPP | HargaJual | Stok</code>",
            parse_mode=ParseMode.HTML,
        )
        return
    sku, name, cat, hpp_s, sell_s, stk_s = parts
    try:
        p = db.upsert_product(sku, name, cat, int(hpp_s), int(sell_s), int(stk_s))
    except ValueError:
        await update.effective_message.reply_text("HPP, HargaJual, dan Stok harus angka bulat.")
        return
    await update.effective_message.reply_text(
        f"Produk disimpan: <code>{html.escape(p.sku)}</code> {html.escape(p.name)} (Stok: {p.stock})",
        parse_mode=ParseMode.HTML,
    )


async def void_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message or not update.effective_user:
        return
    config, db = _svc(context)
    if config.admin_ids and update.effective_user.id not in config.admin_ids:
        await update.effective_message.reply_text("Akses ditolak.")
        return
    if not context.args:
        await update.effective_message.reply_text("Format: <code>/void TRX_CODE</code>", parse_mode=ParseMode.HTML)
        return
    res = db.void_sale(context.args[0])
    if not res:
        await update.effective_message.reply_text("Transaksi tidak ditemukan atau sudah di-void.")
        return
    await update.effective_message.reply_text(
        f"Transaksi <code>{html.escape(res.trx_code)}</code> dibatalkan, stok <code>{html.escape(res.sku)}</code> dikembalikan +{res.qty}.",
        parse_mode=ParseMode.HTML,
    )


async def sell_entry(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    _, db = _svc(context)
    products = db.list_products()
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    f"{p.name} ({_idr(p.sell_price)} | stok {p.stock})",
                    callback_data=f"umkm:sku:{p.sku}",
                )
            ]
            for p in products
        ]
        + [[InlineKeyboardButton("Batal", callback_data="umkm:abort")]]
    )
    prompt = "<b>Catat Penjualan UMKM</b>\nLangkah 1/3: Pilih produk:"
    target = update.callback_query.message if update.callback_query else update.effective_message
    if update.callback_query:
        await update.callback_query.answer()
    await target.reply_text(prompt, parse_mode=ParseMode.HTML, reply_markup=kb)
    return SALE_SKU


async def sell_sku(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    q = update.callback_query
    await q.answer()
    context.user_data["umkm_sku"] = q.data.split(":", 2)[2]
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("1 pcs", callback_data="umkm:qty:1"),
                InlineKeyboardButton("2 pcs", callback_data="umkm:qty:2"),
                InlineKeyboardButton("5 pcs", callback_data="umkm:qty:5"),
                InlineKeyboardButton("10 pcs", callback_data="umkm:qty:10"),
            ]
        ]
    )
    await q.edit_message_text(
        "Langkah 2/3: Pilih jumlah atau ketik angka langsung:", reply_markup=kb
    )
    return SALE_QTY


async def _ask_payment(reply_fn, qty: int, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data["umkm_qty"] = qty
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("Tunai", callback_data="umkm:pay:Tunai"),
                InlineKeyboardButton("QRIS", callback_data="umkm:pay:QRIS"),
                InlineKeyboardButton("Transfer", callback_data="umkm:pay:Transfer"),
            ]
        ]
    )
    await reply_fn("Langkah 3/3: Pilih metode pembayaran:", reply_markup=kb)
    return SALE_PAY


async def sell_qty_btn(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    q = update.callback_query
    await q.answer()
    return await _ask_payment(q.edit_message_text, int(q.data.split(":", 2)[2]), context)


async def sell_qty_txt(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        qty = int(update.effective_message.text.strip())
        if qty <= 0:
            raise ValueError
    except ValueError:
        await update.effective_message.reply_text("Masukkan jumlah bulat positif.")
        return SALE_QTY
    return await _ask_payment(update.effective_message.reply_text, qty, context)


async def sell_pay(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    q = update.callback_query
    await q.answer()
    _, db = _svc(context)
    pay = q.data.split(":", 2)[2]
    try:
        sale = db.record_sale(
            sku=context.user_data.pop("umkm_sku"),
            qty=context.user_data.pop("umkm_qty"),
            payment_method=pay,
            cashier_id=update.effective_user.id,
        )
    except (LookupError, ValueError) as exc:
        await q.edit_message_text(str(exc))
        return ConversationHandler.END

    await q.edit_message_text(
        f"<b>Transaksi Tercatat</b>\n"
        f"Kode   : <code>{html.escape(sale.trx_code)}</code>\n"
        f"Produk : {html.escape(sale.product_name)} x{sale.qty}\n"
        f"Omzet  : <b>{_idr(sale.revenue)}</b>\n"
        f"Laba   : <b>{_idr(sale.profit)}</b>\n"
        f"Metode : {html.escape(sale.payment_method)}",
        parse_mode=ParseMode.HTML,
    )
    return ConversationHandler.END


async def abort_conv(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if update.callback_query:
        await update.callback_query.answer("Dibatalkan")
        await update.callback_query.edit_message_text("Transaksi dibatalkan.")
    elif update.effective_message:
        await update.effective_message.reply_text("Transaksi dibatalkan.")
    return ConversationHandler.END


async def callback_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    q = update.callback_query
    if not q:
        return
    if q.data.startswith("umkm:recap:"):
        await q.answer()
        _, db = _svc(context)
        days = int(q.data.split(":", 2)[2])
        kb = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("Harian (1H)", callback_data="umkm:recap:1"),
                    InlineKeyboardButton("Mingguan (7H)", callback_data="umkm:recap:7"),
                    InlineKeyboardButton("Bulanan (30H)", callback_data="umkm:recap:30"),
                ]
            ]
        )
        await q.edit_message_text(
            _format_recap_html(db, days), parse_mode=ParseMode.HTML, reply_markup=kb
        )


async def text_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    txt = (update.effective_message.text or "").strip()
    if txt == "Rekap Penjualan":
        context.args = ["1"]
        await rekap_command(update, context)
    elif txt == "Katalog Produk":
        await produk_command(update, context)
    elif txt == "Riwayat Transaksi":
        await riwayat_command(update, context)
    else:
        await help_command(update, context)


def build_sale_conversation() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[
            CommandHandler("jual", sell_entry),
            CallbackQueryHandler(sell_entry, pattern=r"^umkm:sell$"),
            MessageHandler(filters.Regex(r"^Catat Penjualan$"), sell_entry),
        ],
        states={
            SALE_SKU: [CallbackQueryHandler(sell_sku, pattern=r"^umkm:sku:")],
            SALE_QTY: [
                CallbackQueryHandler(sell_qty_btn, pattern=r"^umkm:qty:"),
                MessageHandler(filters.TEXT & ~filters.COMMAND, sell_qty_txt),
            ],
            SALE_PAY: [CallbackQueryHandler(sell_pay, pattern=r"^umkm:pay:")],
        },
        fallbacks=[
            CommandHandler("cancel", abort_conv),
            CallbackQueryHandler(abort_conv, pattern=r"^umkm:abort$"),
        ],
        allow_reentry=True,
    )


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.exception("Error bot_umkm_sales: %s", context.error)


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
