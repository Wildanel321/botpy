"""Telegram handlers for agricultural inventory auto-reply Q&A and stock management."""

import logging

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatType
from telegram.error import TelegramError
from telegram.ext import ContextTypes

from config import Config
from database import AgriDatabase
from knowledge_engine import LocalKnowledgeEngine

logger = logging.getLogger("bot_agri.handlers")


def _services(
    context: ContextTypes.DEFAULT_TYPE,
) -> tuple[Config, AgriDatabase, LocalKnowledgeEngine]:
    bot_data = context.application.bot_data
    return bot_data["config"], bot_data["db"], bot_data["engine"]


def _is_admin(user_id: int, config: Config) -> bool:
    return user_id in config.admin_ids


def _topics_keyboard(engine: LocalKnowledgeEngine) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton("Stok Menipis", callback_data="agri:low_stock"),
            InlineKeyboardButton("Semua Stok", callback_data="agri:all_stock"),
        ],
        [
            InlineKeyboardButton("Pupuk", callback_data="agri:cat:Pupuk"),
            InlineKeyboardButton("Benih", callback_data="agri:cat:Benih"),
        ],
        [
            InlineKeyboardButton("Pestisida", callback_data="agri:cat:Pestisida"),
            InlineKeyboardButton("Alsintan", callback_data="agri:cat:Alsintan"),
        ],
        [
            InlineKeyboardButton("SOP FIFO/FEFO", callback_data="agri:faq:sop-fifo-fefo"),
            InlineKeyboardButton("Simpan Pupuk", callback_data="agri:faq:simpan-pupuk"),
        ],
    ]
    return InlineKeyboardMarkup(rows)


def _format_answer(result) -> str:
    lines = [result.text, "", f"Sumber: {result.source} | Skor: {result.confidence}"]
    if result.suggestions:
        lines.append("")
        lines.append("Pertanyaan terkait di knowledge lokal:")
        for s in result.suggestions:
            lines.append(f"- {s}")
    return "\n".join(lines)


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message or not update.effective_user:
        return

    config, _, engine = _services(context)
    name = update.effective_user.first_name or "Rekan Tani"
    ai_label = (
        f"Aktif ({config.ai_mode}: {config.ai_model})"
        if config.ai_mode != "none"
        else "Nonaktif (100% Knowledge Lokal)"
    )
    text = (
        f"Halo, {name}!\n\n"
        "Saya adalah Bot Tanya Jawab Inventaris Pertanian.\n"
        "Kirim pertanyaan langsung di chat ini (contoh: 'stok urea sisa berapa?', "
        "'cara simpan pupuk npk agar tidak menggumpal', atau 'barang apa yang hampir habis?'), "
        "dan saya akan membalas otomatis dari database stok serta knowledge lokal.\n\n"
        f"Mode AI Tambahan: {ai_label}\n"
        "Ketik /help untuk semua perintah atau pilih topik cepat di bawah:"
    )
    await update.effective_message.reply_text(
        text, reply_markup=_topics_keyboard(engine)
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message or not update.effective_user:
        return

    config, _, _ = _services(context)
    lines = [
        "Daftar Perintah Bot Inventaris Pertanian:",
        "/start - Mulai dan tampilkan tombol topik cepat",
        "/topik - Tampilkan daftar kategori & topik FAQ lokal",
        "/stok [kata_kunci] - Cek semua stok atau cari barang tertentu",
        "/menipis - Daftar barang dengan stok <= batas minimum",
        "/tanya <pertanyaan> - Tanya jawab langsung ke knowledge lokal",
        "/help - Bantuan ini",
        "",
        "Tips: Di chat pribadi, cukup ketik pertanyaan biasa tanpa slash (/), "
        "bot akan otomatis menjawab.",
    ]
    if _is_admin(update.effective_user.id, config):
        lines.extend(
            [
                "",
                "Perintah Admin Gudang:",
                "/tambah_stok <KODE> <JUMLAH> [catatan] - Catat barang masuk",
                "/keluar_stok <KODE> <JUMLAH> [catatan] - Catat pengeluaran barang",
                "/tambah_faq <Kategori> | <Pertanyaan> | <KataKunci1,KataKunci2> | <Jawaban>",
                "/reload_kb - Muat ulang knowledge/agri_kb.json tanpa restart bot",
            ]
        )

    await update.effective_message.reply_text("\n".join(lines))


async def topik_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    _, _, engine = _services(context)
    lines = ["Topik Knowledge Lokal Inventaris Pertanian:"]
    for idx, faq in enumerate(engine.faqs, start=1):
        lines.append(f"{idx}. [{faq.category}] {faq.question}")
    await update.effective_message.reply_text(
        "\n".join(lines), reply_markup=_topics_keyboard(engine)
    )


async def stok_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    _, db, _ = _services(context)
    keyword = " ".join(context.args).strip() if context.args else ""
    items = (
        db.find_item_by_code_or_name(keyword) if keyword else db.list_items()
    )
    if not items:
        await update.effective_message.reply_text(
            f"Tidak ditemukan barang inventaris dengan kata kunci '{keyword}'."
        )
        return

    lines = [
        f"Hasil Stok Inventaris ({len(items)} item):"
        if keyword
        else f"Seluruh Stok Inventaris ({len(items)} item):"
    ]
    for it in items:
        flag = " [MENIPIS]" if it.quantity <= it.min_stock else ""
        lines.append(
            f"- [{it.code}] {it.name}{flag}: {it.quantity:g} {it.unit} "
            f"(min {it.min_stock:g}) | {it.location}"
        )
    await update.effective_message.reply_text("\n".join(lines))


async def menipis_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message:
        return
    _, db, _ = _services(context)
    low_items = db.get_low_stock_items()
    if not low_items:
        await update.effective_message.reply_text(
            "Semua item berada di atas batas minimum."
        )
        return

    lines = ["Peringatan Stok Menipis:"]
    for it in low_items:
        lines.append(
            f"- [{it.code}] {it.name}: {it.quantity:g} {it.unit} "
            f"(batas min: {it.min_stock:g} {it.unit})"
        )
    await update.effective_message.reply_text("\n".join(lines))


async def tanya_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not update.effective_message or not update.effective_user:
        return
    _, db, engine = _services(context)
    question = " ".join(context.args).strip() if context.args else ""
    if not question:
        await update.effective_message.reply_text(
            "Format: /tanya <pertanyaan>\nContoh: /tanya bagaimana cara simpan pupuk urea?"
        )
        return

    result = await engine.answer_question(question)
    db.log_qa(update.effective_user.id, question, result.source, result.confidence)
    await update.effective_message.reply_text(_format_answer(result))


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
            f"Format: {cmd_name} <KODE_BARANG> <JUMLAH> [catatan]\n"
            f"Contoh: {cmd_name} PPK-UREA-01 10 distribusi kelompok tani"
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
        "\nPeringatan: stok sekarang berada pada atau di bawah batas minimum!"
        if updated.quantity <= updated.min_stock
        else ""
    )
    await update.effective_message.reply_text(
        f"Stok diperbarui: [{updated.code}] {updated.name}\n"
        f"Jumlah terbaru: {updated.quantity:g} {updated.unit}\n"
        f"Catatan: {reason}{warn}"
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
            "/tambah_faq Kategori | Pertanyaan | kata1, kata2 | Jawaban lengkap\n\n"
            "Contoh:\n"
            "/tambah_faq Pupuk | Kapan waktu pemupukan dasar padi? | pemupukan dasar, tanam | "
            "Lakukan pemupukan dasar 0-7 hari setelah tanam menggunakan NPK dan kompos."
        )
        return

    category, question, kw_raw, answer = parts
    keywords = [k.strip() for k in kw_raw.split(",") if k.strip()]
    entry = db.add_custom_faq(category, question, keywords, answer)
    engine.reload()
    await update.effective_message.reply_text(
        f"Knowledge baru ditambahkan ({entry.id}) dan indeks TF-IDF diperbarui."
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
        f"Knowledge base dimuat ulang. Total entri FAQ aktif: {len(engine.faqs)}."
    )


async def auto_reply_message(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Auto-reply to natural language questions using local knowledge and inventory."""
    msg = update.effective_message
    user = update.effective_user
    if not msg or not msg.text or not user or user.is_bot:
        return

    config, db, engine = _services(context)
    text = msg.text.strip()
    chat_type = msg.chat.type if msg.chat else ChatType.PRIVATE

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
            text = text.replace(f"@{bot_username}", "").replace(f"@{context.bot.username}", "").strip()
        text = text.lstrip("?").strip()

    result = await engine.answer_question(text)
    db.log_qa(user.id, text, result.source, result.confidence)
    await msg.reply_text(_format_answer(result))


async def callback_handler(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    query = update.callback_query
    if not query:
        return
    await query.answer()

    _, db, engine = _services(context)
    data = query.data or ""

    if data == "agri:low_stock":
        low = db.get_low_stock_items()
        if not low:
            await query.message.reply_text("Semua stok berada di atas batas minimum.")
            return
        lines = ["Stok Menipis (<= batas minimum):"]
        for it in low:
            lines.append(
                f"- [{it.code}] {it.name}: {it.quantity:g} {it.unit} (min {it.min_stock:g})"
            )
        await query.message.reply_text("\n".join(lines))
    elif data == "agri:all_stock":
        items = db.list_items()
        lines = [f"Ringkasan Stok ({len(items)} item):"]
        for it in items:
            lines.append(f"- [{it.code}] {it.name}: {it.quantity:g} {it.unit}")
        await query.message.reply_text("\n".join(lines))
    elif data.startswith("agri:cat:"):
        category = data.split(":", 2)[2]
        items = db.list_items(category=category)
        lines = [f"Stok Kategori {category}:"]
        for it in items:
            lines.append(
                f"- [{it.code}] {it.name}: {it.quantity:g} {it.unit} | {it.location}"
            )
        await query.message.reply_text("\n".join(lines))
    elif data.startswith("agri:faq:"):
        faq_id = data.split(":", 2)[2]
        match = next((f for f in engine.faqs if f.id == faq_id), None)
        if match:
            await query.message.reply_text(
                f"[{match.category}] {match.question}\n\n{match.answer}"
            )


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.exception("Error saat memproses update: %s", context.error)
    if isinstance(update, Update) and update.effective_message:
        try:
            await update.effective_message.reply_text(
                "Terjadi kesalahan internal saat mencari jawaban. Silakan coba lagi."
            )
        except TelegramError:
            pass
