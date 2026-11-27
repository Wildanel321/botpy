"""Telegram UI formatters, persistent reply keyboard, and interactive inline builders."""

import html
import math

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

from database import FaqEntry, InventoryItem

FAQ_PAGE_SIZE = 5

PRESET_QUESTIONS: dict[str, tuple[str, str]] = {
    "urea": ("Cek stok pupuk Urea", "stok pupuk urea sisa berapa?"),
    "low": ("Barang yang hampir habis", "barang apa saja yang hampir habis?"),
    "npk": ("Cara simpan pupuk NPK", "bagaimana cara menyimpan pupuk Urea dan NPK agar tidak menggumpal?"),
    "fifo": ("Aturan FIFO dan FEFO", "bagaimana aturan pengeluaran barang FIFO dan FEFO?"),
    "sprayer": ("Perawatan sprayer elektrik", "bagaimana prosedur perawatan knapsack sprayer elektrik?"),
}


def stock_bar(qty: float, min_stock: float, width: int = 8) -> str:
    """Render a compact visual stock gauge relative to 2x minimum threshold."""
    cap = max(min_stock * 2.0, 1.0)
    ratio = max(0.0, min(1.0, qty / cap))
    filled = round(ratio * width)
    bar = ("#" * filled) + ("-" * (width - filled))
    status = "MENIPIS" if qty <= min_stock else "AMAN"
    return f"[{bar}] {status}"


def main_reply_keyboard(is_admin: bool) -> ReplyKeyboardMarkup:
    rows = [
        [KeyboardButton("Stok Menipis"), KeyboardButton("Semua Stok")],
        [KeyboardButton("Kategori Barang"), KeyboardButton("Topik & SOP")],
        [KeyboardButton("Contoh Tanya"), KeyboardButton("Bantuan")],
    ]
    if is_admin:
        rows.append([KeyboardButton("Ringkasan Gudang"), KeyboardButton("Reload KB")])
    return ReplyKeyboardMarkup(rows, resize_keyboard=True, is_persistent=True)


def home_inline_keyboard(total_items: int, low_count: int, total_faqs: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    f"Stok Menipis ({low_count})", callback_data="agri:low_stock"
                ),
                InlineKeyboardButton(
                    f"Semua Stok ({total_items})", callback_data="agri:all_stock"
                ),
            ],
            [
                InlineKeyboardButton("Jelajahi Kategori", callback_data="agri:cats"),
                InlineKeyboardButton(
                    f"Daftar SOP ({total_faqs})", callback_data="agri:faqlist:ALL:0"
                ),
            ],
            [
                InlineKeyboardButton("Contoh Pertanyaan Cepat", callback_data="agri:presets"),
            ],
        ]
    )


def categories_keyboard(
    categories: list[str], item_counts: dict[str, int], faq_counts: dict[str, int]
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for cat in categories:
        i_cnt = item_counts.get(cat, 0)
        f_cnt = faq_counts.get(cat, 0)
        label = f"{cat} ({i_cnt} barang | {f_cnt} SOP)"
        rows.append([InlineKeyboardButton(label, callback_data=f"agri:cat:{cat}")])
    rows.append(
        [
            InlineKeyboardButton("Semua SOP", callback_data="agri:faqlist:ALL:0"),
            InlineKeyboardButton("Menu Utama", callback_data="agri:home"),
        ]
    )
    return InlineKeyboardMarkup(rows)


def category_detail_keyboard(category: str, items: list[InventoryItem]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for it in items:
        flag = " [MENIPIS]" if it.quantity <= it.min_stock else ""
        rows.append(
            [
                InlineKeyboardButton(
                    f"{it.code} | {it.name[:24]}{flag}",
                    callback_data=f"agri:item:{it.code}",
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(
                f"Lihat SOP {category}", callback_data=f"agri:faqlist:{category}:0"
            ),
            InlineKeyboardButton("Semua Kategori", callback_data="agri:cats"),
        ]
    )
    return InlineKeyboardMarkup(rows)


def item_detail_keyboard(item: InventoryItem, is_admin: bool) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if is_admin:
        rows.append(
            [
                InlineKeyboardButton("-5", callback_data=f"agri:adj:{item.code}:-5"),
                InlineKeyboardButton("-1", callback_data=f"agri:adj:{item.code}:-1"),
                InlineKeyboardButton("+1", callback_data=f"agri:adj:{item.code}:1"),
                InlineKeyboardButton("+5", callback_data=f"agri:adj:{item.code}:5"),
                InlineKeyboardButton("+10", callback_data=f"agri:adj:{item.code}:10"),
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(
                f"Kembali ke {item.category}", callback_data=f"agri:cat:{item.category}"
            ),
            InlineKeyboardButton("Stok Menipis", callback_data="agri:low_stock"),
        ]
    )
    return InlineKeyboardMarkup(rows)


def faq_list_keyboard(
    faqs: list[FaqEntry], categories: list[str], active_cat: str, page: int
) -> tuple[str, InlineKeyboardMarkup]:
    filtered = (
        faqs
        if active_cat == "ALL"
        else [f for f in faqs if f.category.lower() == active_cat.lower()]
    )
    total_pages = max(1, math.ceil(len(filtered) / FAQ_PAGE_SIZE))
    page = max(0, min(page, total_pages - 1))
    start = page * FAQ_PAGE_SIZE
    slice_faqs = filtered[start : start + FAQ_PAGE_SIZE]

    cat_label = "Semua Kategori" if active_cat == "ALL" else active_cat
    lines = [
        f"<b>Knowledge Lokal &amp; SOP ({html.escape(cat_label)})</b>",
        f"<i>Halaman {page + 1} dari {total_pages} | Total {len(filtered)} topik</i>",
        "",
    ]
    rows: list[list[InlineKeyboardButton]] = []
    for idx, faq in enumerate(slice_faqs, start=start + 1):
        lines.append(f"<b>{idx}.</b> [{html.escape(faq.category)}] {html.escape(faq.question)}")
        short_q = faq.question if len(faq.question) <= 36 else faq.question[:33] + "..."
        rows.append(
            [InlineKeyboardButton(f"{idx}. {short_q}", callback_data=f"agri:faq:{faq.id}")]
        )

    nav_row: list[InlineKeyboardButton] = []
    if page > 0:
        nav_row.append(
            InlineKeyboardButton("<< Sebelumnya", callback_data=f"agri:faqlist:{active_cat}:{page - 1}")
        )
    if page + 1 < total_pages:
        nav_row.append(
            InlineKeyboardButton("Berikutnya >>", callback_data=f"agri:faqlist:{active_cat}:{page + 1}")
        )
    if nav_row:
        rows.append(nav_row)

    filter_row = [InlineKeyboardButton("Semua", callback_data="agri:faqlist:ALL:0")]
    for cat in categories[:3]:
        filter_row.append(
            InlineKeyboardButton(cat, callback_data=f"agri:faqlist:{cat}:0")
        )
    rows.append(filter_row)
    if len(categories) > 3:
        rows.append(
            [
                InlineKeyboardButton(cat, callback_data=f"agri:faqlist:{cat}:0")
                for cat in categories[3:]
            ]
        )
    rows.append([InlineKeyboardButton("Menu Utama", callback_data="agri:home")])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


def presets_keyboard() -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(label, callback_data=f"agri:ask:{key}")]
        for key, (label, _) in PRESET_QUESTIONS.items()
    ]
    rows.append([InlineKeyboardButton("Menu Utama", callback_data="agri:home")])
    return InlineKeyboardMarkup(rows)


def answer_inline_keyboard(
    suggestions: list[tuple[str, str]], matched_codes: list[str]
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for code in matched_codes[:3]:
        rows.append(
            [
                InlineKeyboardButton(
                    f"Detail & Aksi [{code}]", callback_data=f"agri:item:{code}"
                )
            ]
        )
    for faq_id, question in suggestions[:3]:
        short_q = question if len(question) <= 38 else question[:35] + "..."
        rows.append(
            [InlineKeyboardButton(f"Terkait: {short_q}", callback_data=f"agri:faq:{faq_id}")]
        )
    rows.append(
        [
            InlineKeyboardButton("Topik SOP", callback_data="agri:faqlist:ALL:0"),
            InlineKeyboardButton("Kategori", callback_data="agri:cats"),
        ]
    )
    return InlineKeyboardMarkup(rows)


def format_home_card(name: str, summary: dict, total_faqs: int, ai_label: str) -> str:
    return (
        f"<b>Asisten Inventaris Pertanian</b>\n"
        f"Halo, <b>{html.escape(name)}</b>! Silakan ketik pertanyaan langsung atau gunakan menu tombol.\n\n"
        f"<b>Ringkasan Gudang Saat Ini</b>\n"
        f"<blockquote>"
        f"Total Barang : <b>{summary['total_items']}</b> item\n"
        f"Stok Menipis : <b>{summary['low_count']}</b> item\n"
        f"Knowledge SOP: <b>{total_faqs}</b> topik lokal\n"
        f"Mode AI      : {html.escape(ai_label)}"
        f"</blockquote>\n"
        f"Contoh pertanyaan: <i>stok urea sisa berapa?</i> atau <i>cara simpan benih padi</i>"
    )


def format_item_card(item: InventoryItem) -> str:
    gauge = stock_bar(item.quantity, item.min_stock)
    return (
        f"<b>Detail Barang Inventaris</b>\n"
        f"Nama     : <b>{html.escape(item.name)}</b>\n"
        f"Kode     : <code>{html.escape(item.code)}</code>\n"
        f"Kategori : {html.escape(item.category)}\n"
        f"Stok     : <b>{item.quantity:g} {html.escape(item.unit)}</b> (min {item.min_stock:g})\n"
        f"Status   : <code>{html.escape(gauge)}</code>\n"
        f"Lokasi   : {html.escape(item.location)}\n"
        f"Exp Date : {html.escape(item.expiry_date)}\n"
        f"Update   : {html.escape(item.updated_at)} UTC\n"
        f"<blockquote>{html.escape(item.notes or 'Tidak ada catatan.')}</blockquote>"
    )


def format_stock_list_html(title: str, items: list[InventoryItem]) -> str:
    lines = [f"<b>{html.escape(title)}</b>", ""]
    for it in items:
        gauge = stock_bar(it.quantity, it.min_stock, width=6)
        lines.append(
            f"<code>{html.escape(it.code)}</code> <b>{html.escape(it.name)}</b>\n"
            f"  {it.quantity:g} {html.escape(it.unit)} (min {it.min_stock:g}) | <code>{gauge}</code>\n"
            f"  Lokasi: {html.escape(it.location)}"
        )
    return "\n".join(lines)


def format_answer_html(result) -> str:
    escaped_body = html.escape(result.text)
    return (
        f"<blockquote>{escaped_body}</blockquote>\n\n"
        f"<i>Sumber: {html.escape(result.source)} | Skor kecocokan: {result.confidence}</i>"
    )


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
