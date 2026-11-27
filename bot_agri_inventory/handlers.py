"""Telegram handlers for agricultural inventory auto-reply Q&A and interactive UI."""

import html
import logging
from collections import Counter

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatType, ParseMode
from telegram.error import BadRequest, TelegramError
from telegram.ext import ContextTypes

from config import Config
from database import AgriDatabase
from knowledge_engine import LocalKnowledgeEngine
from ui import (
    PRESET_QUESTIONS,
    answer_inline_keyboard,
    categories_keyboard,
    category_detail_keyboard,
    faq_list_keyboard,
    format_answer_html,
    format_home_card,
    format_item_card,
    format_stock_list_html,
    home_inline_keyboard,
    item_detail_keyboard,
    main_reply_keyboard,
    presets_keyboard,
)

logger = logging.getLogger("bot_agri.handlers")


def _services(
    context: ContextTypes.DEFAULT_TYPE,
) -> tuple[Config, AgriDatabase, LocalKnowledgeEngine]:
    bot_data = context.application.bot_data
    return bot_data["config"], bot_data["db"], bot_data["engine"]


def _is_admin(user_id: int, config: Config) -> bool:
    return user_id in config.admin_ids


def _faq_counts(engine: LocalKnowledgeEngine) -> dict[str, int]:
    return dict(Counter(f.category for f in engine.faqs))


def _ai_label(config: Config) -> str:
    if config.ai_mode == "none":
        return "Nonaktif (100% Knowledge Lokal)"
    return f"Aktif ({config.ai_mode}: {config.ai_model})"


async def _safe_edit(query, text: str, reply_markup=None) -> None:
    try:
        await query.edit_message_text(
            text=text, parse_mode=ParseMode.HTML, reply_markup=reply_markup
        )
    except BadRequest as exc:
        if "Message is not modified" not in str(exc):
            raise


async def _send_home_card(
    reply_fn, user_name: str, config: Config, db: AgriDatabase, engine: LocalKnowledgeEngine
) -> None:
    summary = db.get_inventory_summary()
    card = format_home_card(user_name, summary, len(engine.faqs), _ai_label(config))
    kb = home_inline_keyboard(
        summary["total_items"], summary["low_count"], len(engine.faqs)
    )
    await reply_fn(card, parse_mode=ParseMode.HTML, reply_markup=kb)


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message or not update.effective_user:
        return

    config, db, engine = _services(context)
    name = update.effective_user.first_name or "Rekan Tani"
    is_admin = _is_admin(update.effective_user.id, config)

    chat_type = (
        update.effective_message.chat.type
        if update.effective_message.chat
        else ChatType.PRIVATE
    )
    if chat_type == ChatType.PRIVATE:
        await update.effective_message.reply_text(
            "Menu cepat diaktifkan di bawah.",
            reply_markup=main_reply_keyboard(is_admin),
        )

    await _send_home_card(
        update.effective_message.reply_text, name, config, db, engine
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message or not update.effective_user:
        return

    config, _, _ = _services(context)
    lines = [
        "<b>Panduan Bot Inventaris Pertanian</b>",
        "",
        "<b>Perintah Utama:</b>",
        "<code>/start</code> - Buka beranda &amp; aktifkan menu cepat",
        "<code>/topik</code> - Jelajahi seluruh SOP &amp; FAQ lokal (berhalaman)",
        "<code>/stok [kata]</code> - Cek seluruh stok atau cari barang",
        "<code>/menipis</code> - Cek item di bawah batas minimum",
        "<code>/tanya &lt;soal&gt;</code> - Tanya jawab langsung ke knowledge lokal",
        "",
        "<i>Tips: Di chat pribadi, cukup ketik pertanyaan biasa tanpa slash (/).</i>",
    ]
    if _is_admin(update.effective_user.id, config):
        lines.extend(
            [
                "",
                "<b>Perintah Admin Gudang:</b>",
                "<code>/tambah_stok KODE JUMLAH [catatan]</code>",
                "<code>/keluar_stok KODE JUMLAH [catatan]</code>",
                "<code>/tambah_faq Kategori | Pertanyaan | kata1,kata2 | Jawaban</code>",
                "<code>/reload_kb</code> - Muat ulang knowledge/agri_kb.json",
            ]
        )

    await update.effective_message.reply_text(
        "\n".join(lines), parse_mode=ParseMode.HTML
    )


async def topik_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    _, _, engine = _services(context)
    text, kb = faq_list_keyboard(engine.faqs, engine.categories, "ALL", 0)
    await update.effective_message.reply_text(
        text, parse_mode=ParseMode.HTML, reply_markup=kb
    )


async def stok_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    _, db, _ = _services(context)
    keyword = " ".join(context.args).strip() if context.args else ""
    items = db.find_item_by_code_or_name(keyword) if keyword else db.list_items()
    if not items:
        await update.effective_message.reply_text(
            f"Tidak ditemukan barang inventaris dengan kata kunci <code>{html.escape(keyword)}</code>.",
            parse_mode=ParseMode.HTML,
        )
        return

    title = (
        f"Hasil Pencarian Stok: {keyword} ({len(items)} item)"
        if keyword
        else f"Seluruh Stok Inventaris ({len(items)} item)"
    )
    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    f"Detail [{it.code}] {it.name[:22]}",
                    callback_data=f"agri:item:{it.code}",
                )
            ]
            for it in items[:6]
        ]
        + [[InlineKeyboardButton("Jelajahi Kategori", callback_data="agri:cats")]]
    )
    await update.effective_message.reply_text(
        format_stock_list_html(title, items),
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


async def menipis_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    _, db, _ = _services(context)
    low_items = db.get_low_stock_items()
    if not low_items:
        await update.effective_message.reply_text(
            "<b>Status Aman:</b> Semua item berada di atas batas minimum.",
            parse_mode=ParseMode.HTML,
        )
        return

    kb = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    f"Kelola [{it.code}] {it.name[:22]}",
                    callback_data=f"agri:item:{it.code}",
                )
            ]
            for it in low_items
        ]
        + [[InlineKeyboardButton("Menu Utama", callback_data="agri:home")]]
    )
    await update.effective_message.reply_text(
        format_stock_list_html(
            f"Peringatan Stok Menipis ({len(low_items)} item)", low_items
        ),
        parse_mode=ParseMode.HTML,
        reply_markup=kb,
    )


async def tanya_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message or not update.effective_user:
        return
    _, db, engine = _services(context)
    question = " ".join(context.args).strip() if context.args else ""
    if not question:
        await update.effective_message.reply_text(
            "Format: <code>/tanya &lt;pertanyaan&gt;</code>\n"
            "Contoh: <code>/tanya bagaimana cara simpan pupuk urea?</code>",
            parse_mode=ParseMode.HTML,
            reply_markup=presets_keyboard(),
        )
        return

    result = await engine.answer_question(question)
    db.log_qa(update.effective_user.id, question, result.source, result.confidence)
    await update.effective_message.reply_text(
        format_answer_html(result),
        parse_mode=ParseMode.HTML,
        reply_markup=answer_inline_keyboard(result.suggestions, result.matched_codes),
    )


async def tambah_stok_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    await _adjust_stock_handler(update, context, sign=1)


async def keluar_stok_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    await _adjust_stock_handler(update, context, sign=-1)


async def _adjust_stock_handler(
    update: Update, context: ContextTypes.DEFAULT_TYPE, sign: int
) -> None:
    if not update.effective_message or not update.effective_user:
        return

    config, db, _ = _services(context)
    if not _is_admin(update.effective_user.id, config):
        await update.effective_message.reply_text(
            "Akses ditolak. Perubahan stok hanya untuk admin gudang."
        )
        return

    cmd_name = "/tambah_stok" if sign > 0 else "/keluar_stok"
    if not context.args or len(context.args) < 2:
        await update.effective_message.reply_text(
            f"Format: <code>{cmd_name} KODE JUMLAH [catatan]</code>\n"
            f"Contoh: <code>{cmd_name} PPK-UREA-01 10 distribusi kelompok tani</code>",
            parse_mode=ParseMode.HTML,
        )
        return

    code = context.args[0]
    try:
        amount = float(context.args[1])
        if amount <= 0:
            raise ValueError
    except ValueError:
        await update.effective_message.reply_text("Jumlah harus angka positif.")
        return

    reason = " ".join(context.args[2:]).strip() or (
        "Barang masuk" if sign > 0 else "Barang keluar"
    )
    try:
        updated = db.adjust_stock(
            code=code,
            delta=sign * amount,
            actor_id=update.effective_user.id,
            reason=reason,
        )
    except (LookupError, ValueError) as exc:
        await update.effective_message.reply_text(str(exc))
        return

    warn = (
        "\n<b>Peringatan:</b> Stok berada pada atau di bawah batas minimum!"
        if updated.quantity <= updated.min_stock
        else ""
    )
    await update.effective_message.reply_text(
        f"<b>Stok Diperbarui</b>\n"
        f"<code>{html.escape(updated.code)}</code> {html.escape(updated.name)}\n"
        f"Jumlah terbaru: <b>{updated.quantity:g} {html.escape(updated.unit)}</b>\n"
        f"Catatan: {html.escape(reason)}{warn}",
        parse_mode=ParseMode.HTML,
        reply_markup=item_detail_keyboard(updated, is_admin=True),
    )


async def tambah_faq_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not update.effective_message or not update.effective_user:
        return

    config, db, engine = _services(context)
    if not _is_admin(update.effective_user.id, config):
        await update.effective_message.reply_text(
            "Akses ditolak. Penambahan knowledge FAQ hanya untuk admin."
        )
        return

    raw = " ".join(context.args).strip() if context.args else ""
    parts = [p.strip() for p in raw.split("|")]
    if len(parts) != 4 or any(not p for p in parts):
        await update.effective_message.reply_text(
            "Format:\n"
            "<code>/tambah_faq Kategori | Pertanyaan | kata1, kata2 | Jawaban lengkap</code>\n\n"
            "Contoh:\n"
            "<code>/tambah_faq Pupuk | Kapan pemupukan dasar padi? | pemupukan dasar, tanam | "
            "Lakukan pemupukan dasar 0-7 hari setelah tanam memakai NPK dan kompos.</code>",
            parse_mode=ParseMode.HTML,
        )
        return

    category, question, kw_raw, answer = parts
    keywords = [k.strip() for k in kw_raw.split(",") if k.strip()]
    entry = db.add_custom_faq(category, question, keywords, answer)
    engine.reload()
    await update.effective_message.reply_text(
        f"Knowledge baru ditambahkan (<code>{html.escape(entry.id)}</code>) "
        "dan indeks TF-IDF diperbarui.",
        parse_mode=ParseMode.HTML,
    )


async def reload_kb_command(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    if not update.effective_message or not update.effective_user:
        return
    config, _, engine = _services(context)
    if not _is_admin(update.effective_user.id, config):
        await update.effective_message.reply_text("Akses ditolak.")
        return

    engine.reload()
    await update.effective_message.reply_text(
        f"Knowledge base dimuat ulang. Total entri FAQ aktif: <b>{len(engine.faqs)}</b>.",
        parse_mode=ParseMode.HTML,
    )


async def _send_warehouse_summary(
    update: Update, config: Config, db: AgriDatabase, engine: LocalKnowledgeEngine
) -> None:
    if not update.effective_message or not update.effective_user:
        return
    if not _is_admin(update.effective_user.id, config):
        await update.effective_message.reply_text("Akses ditolak.")
        return
    summary = db.get_inventory_summary()
    lines = [
        "<b>Ringkasan Operasional Gudang</b>",
        f"- Total item inventaris: <b>{summary['total_items']}</b>",
        f"- Item stok menipis: <b>{summary['low_count']}</b>",
        f"- Total entri SOP/FAQ: <b>{len(engine.faqs)}</b>",
        f"- Total tanya jawab tercatat: <b>{summary['total_qa']}</b>",
        "",
        "<b>Mutasi Stok Terbaru:</b>",
    ]
    moves = summary["recent_moves"]
    if not moves:
        lines.append("- Belum ada mutasi stok.")
    for m in moves:
        sign = "+" if m["delta"] > 0 else ""
        lines.append(
            f"- <code>{html.escape(m['item_code'])}</code> ({sign}{m['delta']:g} -> {m['new_quantity']:g}) | {html.escape(m['reason'])}"
        )
    await update.effective_message.reply_text(
        "\n".join(lines), parse_mode=ParseMode.HTML
    )


async def auto_reply_message(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Handle persistent ReplyKeyboard shortcuts and auto-reply Q&A."""
    msg = update.effective_message
    user = update.effective_user
    if not msg or not msg.text or not user or user.is_bot:
        return

    config, db, engine = _services(context)
    text = msg.text.strip()
    chat_type = msg.chat.type if msg.chat else ChatType.PRIVATE

    if chat_type == ChatType.PRIVATE:
        if text == "Stok Menipis":
            await menipis_command(update, context)
            return
        if text == "Semua Stok":
            context.args = []
            await stok_command(update, context)
            return
        if text == "Kategori Barang":
            summary = db.get_inventory_summary()
            kb = categories_keyboard(
                engine.categories, summary["by_category"], _faq_counts(engine)
            )
            await msg.reply_text(
                "<b>Pilih Kategori Inventaris &amp; SOP:</b>",
                parse_mode=ParseMode.HTML,
                reply_markup=kb,
            )
            return
        if text == "Topik & SOP":
            await topik_command(update, context)
            return
        if text == "Contoh Tanya":
            await msg.reply_text(
                "<b>Pilih Contoh Pertanyaan Cepat:</b>\n"
                "Tap salah satu tombol untuk menguji respon bot secara instan.",
                parse_mode=ParseMode.HTML,
                reply_markup=presets_keyboard(),
            )
            return
        if text == "Bantuan":
            await help_command(update, context)
            return
        if text == "Ringkasan Gudang":
            await _send_warehouse_summary(update, config, db, engine)
            return
        if text == "Reload KB":
            await reload_kb_command(update, context)
            return

    if chat_type in (ChatType.GROUP, ChatType.SUPERGROUP) and not config.group_reply_all:
        bot_username = (context.bot.username or "").lower()
        is_mention = bot_username and f"@{bot_username}" in text.lower()
        is_reply_to_bot = (
            msg.reply_to_message is not None
            and msg.reply_to_message.from_user is not None
            and msg.reply_to_message.from_user.id == context.bot.id
        )
        is_question_prefix = text.startswith("?")
        if not (is_mention or is_reply_to_bot or is_question_prefix):
            return
        if bot_username:
            text = (
                text.replace(f"@{bot_username}", "")
                .replace(f"@{context.bot.username}", "")
                .strip()
            )
        text = text.lstrip("?").strip()

    result = await engine.answer_question(text)
    db.log_qa(user.id, text, result.source, result.confidence)
    await msg.reply_text(
        format_answer_html(result),
        parse_mode=ParseMode.HTML,
        reply_markup=answer_inline_keyboard(result.suggestions, result.matched_codes),
    )


async def callback_handler(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    if not query or not update.effective_user:
        return

    config, db, engine = _services(context)
    data = query.data or ""
    is_admin = _is_admin(update.effective_user.id, config)

    if data == "agri:home":
        await query.answer()
        summary = db.get_inventory_summary()
        name = update.effective_user.first_name or "Rekan Tani"
        await _safe_edit(
            query,
            format_home_card(name, summary, len(engine.faqs), _ai_label(config)),
            reply_markup=home_inline_keyboard(
                summary["total_items"], summary["low_count"], len(engine.faqs)
            ),
        )
        return

    if data == "agri:cats":
        await query.answer()
        summary = db.get_inventory_summary()
        await _safe_edit(
            query,
            "<b>Pilih Kategori Inventaris &amp; SOP:</b>",
            reply_markup=categories_keyboard(
                engine.categories, summary["by_category"], _faq_counts(engine)
            ),
        )
        return

    if data == "agri:presets":
        await query.answer()
        await _safe_edit(
            query,
            "<b>Contoh Pertanyaan Cepat</b>\nTap tombol di bawah untuk langsung melihat jawaban bot:",
            reply_markup=presets_keyboard(),
        )
        return

    if data.startswith("agri:ask:"):
        key = data.split(":", 2)[2]
        preset = PRESET_QUESTIONS.get(key)
        if not preset:
            await query.answer("Contoh tidak ditemukan.", show_alert=True)
            return
        await query.answer("Mencari jawaban...")
        _, question = preset
        result = await engine.answer_question(question)
        db.log_qa(update.effective_user.id, question, result.source, result.confidence)
        await query.message.reply_text(
            f"<b>Pertanyaan:</b> <i>{html.escape(question)}</i>\n\n{format_answer_html(result)}",
            parse_mode=ParseMode.HTML,
            reply_markup=answer_inline_keyboard(result.suggestions, result.matched_codes),
        )
        return

    if data == "agri:low_stock":
        await query.answer()
        low = db.get_low_stock_items()
        if not low:
            await _safe_edit(
                query,
                "<b>Status Aman:</b> Semua stok berada di atas batas minimum.",
                reply_markup=InlineKeyboardMarkup(
                    [[InlineKeyboardButton("Menu Utama", callback_data="agri:home")]]
                ),
            )
            return
        kb = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        f"Detail [{it.code}] {it.name[:22]}",
                        callback_data=f"agri:item:{it.code}",
                    )
                ]
                for it in low
            ]
            + [[InlineKeyboardButton("Menu Utama", callback_data="agri:home")]]
        )
        await _safe_edit(
            query,
            format_stock_list_html(f"Stok Menipis ({len(low)} item)", low),
            reply_markup=kb,
        )
        return

    if data == "agri:all_stock":
        await query.answer()
        items = db.list_items()
        kb = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        f"Detail [{it.code}] {it.name[:22]}",
                        callback_data=f"agri:item:{it.code}",
                    )
                ]
                for it in items[:6]
            ]
            + [
                [
                    InlineKeyboardButton("Jelajahi per Kategori", callback_data="agri:cats"),
                    InlineKeyboardButton("Menu Utama", callback_data="agri:home"),
                ]
            ]
        )
        await _safe_edit(
            query,
            format_stock_list_html(f"Seluruh Stok ({len(items)} item)", items),
            reply_markup=kb,
        )
        return

    if data.startswith("agri:cat:"):
        await query.answer()
        category = data.split(":", 2)[2]
        items = db.list_items(category=category)
        if not items:
            faq_text, faq_kb = faq_list_keyboard(engine.faqs, engine.categories, category, 0)
            await _safe_edit(query, faq_text, reply_markup=faq_kb)
            return
        await _safe_edit(
            query,
            format_stock_list_html(f"Stok Kategori {category}", items),
            reply_markup=category_detail_keyboard(category, items),
        )
        return

    if data.startswith("agri:item:"):
        await query.answer()
        code = data.split(":", 2)[2]
        item = db.get_item_by_code(code)
        if not item:
            await query.answer("Barang tidak ditemukan.", show_alert=True)
            return
        await _safe_edit(
            query,
            format_item_card(item),
            reply_markup=item_detail_keyboard(item, is_admin),
        )
        return

    if data.startswith("agri:adj:"):
        if not is_admin:
            await query.answer("Khusus admin gudang.", show_alert=True)
            return
        _, _, code, raw_delta = data.split(":", 3)
        delta = float(raw_delta)
        try:
            updated = db.adjust_stock(
                code=code,
                delta=delta,
                actor_id=update.effective_user.id,
                reason=f"Quick button {raw_delta} via Telegram UI",
            )
            await query.answer(
                f"Stok {updated.code} menjadi {updated.quantity:g} {updated.unit}"
            )
            await _safe_edit(
                query,
                format_item_card(updated),
                reply_markup=item_detail_keyboard(updated, is_admin=True),
            )
        except (LookupError, ValueError) as exc:
            await query.answer(str(exc), show_alert=True)
        return

    if data.startswith("agri:faqlist:"):
        await query.answer()
        _, _, cat, page_raw = data.split(":", 3)
        text, kb = faq_list_keyboard(engine.faqs, engine.categories, cat, int(page_raw))
        await _safe_edit(query, text, reply_markup=kb)
        return

    if data.startswith("agri:faq:"):
        await query.answer()
        faq_id = data.split(":", 2)[2]
        match = next((f for f in engine.faqs if f.id == faq_id), None)
        if not match:
            await query.answer("Topik tidak ditemukan.", show_alert=True)
            return
        body = (
            f"<b>[{html.escape(match.category)}] {html.escape(match.question)}</b>\n\n"
            f"<blockquote>{html.escape(match.answer)}</blockquote>\n\n"
            f"<i>Sumber: Knowledge Lokal ({html.escape(match.id)})</i>"
        )
        kb = InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton(
                        f"SOP {match.category}",
                        callback_data=f"agri:faqlist:{match.category}:0",
                    ),
                    InlineKeyboardButton("Semua SOP", callback_data="agri:faqlist:ALL:0"),
                ],
                [InlineKeyboardButton("Menu Utama", callback_data="agri:home")],
            ]
        )
        await _safe_edit(query, body, reply_markup=kb)


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.exception("Error saat memproses update: %s", context.error)
    if isinstance(update, Update) and update.effective_message:
        try:
            await update.effective_message.reply_text(
                "Terjadi kesalahan internal saat mencari jawaban. Silakan coba lagi."
            )
        except TelegramError:
            pass


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
