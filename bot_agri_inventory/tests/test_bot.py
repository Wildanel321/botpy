"""Unit and integration tests for bot_agri_inventory."""

import shutil
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import handlers
from config import Config
from database import AgriDatabase
from knowledge_engine import LocalKnowledgeEngine

SRC_KB = Path(__file__).resolve().parent.parent / "knowledge" / "agri_kb.json"


def make_env(tmp_path, admin_ids=(1001,)):
    kb_copy = tmp_path / "agri_kb.json"
    shutil.copyfile(SRC_KB, kb_copy)
    config = Config(
        bot_token="111222:TEST_AGRI",
        admin_ids=frozenset(admin_ids),
        db_path=tmp_path / "agri.db",
        kb_path=kb_copy,
        log_path=tmp_path / "agri.log",
        log_level="INFO",
        min_confidence=0.18,
        group_reply_all=False,
        ai_mode="none",
        ai_base_url="http://localhost:11434",
        ai_model="qwen2.5:1.5b",
        ai_api_key="",
        ai_timeout_sec=5.0,
    )
    db = AgriDatabase(config.db_path)
    db.init_schema_and_seed(config.kb_path)
    engine = LocalKnowledgeEngine(config.kb_path, db, config)
    return config, db, engine


def make_update(text="", user_id=2001, chat_type="private", reply_to_bot=False):
    msg = SimpleNamespace(
        text=text,
        reply_text=AsyncMock(),
        chat=SimpleNamespace(type=chat_type),
        reply_to_message=(
            SimpleNamespace(from_user=SimpleNamespace(id=999999))
            if reply_to_bot
            else None
        ),
    )
    user = SimpleNamespace(id=user_id, first_name="Petani", is_bot=False)
    return SimpleNamespace(effective_message=msg, effective_user=user)


def make_callback_update(data: str, user_id=2001):
    msg = SimpleNamespace(reply_text=AsyncMock())
    query = SimpleNamespace(
        data=data,
        answer=AsyncMock(),
        edit_message_text=AsyncMock(),
        message=msg,
    )
    user = SimpleNamespace(id=user_id, first_name="Petani", is_bot=False)
    return SimpleNamespace(callback_query=query, effective_user=user)


def make_context(config, db, engine, args=None):
    app = SimpleNamespace(
        bot_data={"config": config, "db": db, "engine": engine}
    )
    bot = SimpleNamespace(id=999999, username="agri_test_bot")
    return SimpleNamespace(args=args or [], application=app, bot=bot)


@pytest.mark.asyncio
async def test_start_sends_reply_keyboard_and_html_home_card(tmp_path):
    config, db, engine = make_env(tmp_path)
    update = make_update(user_id=2001)
    ctx = make_context(config, db, engine)

    await handlers.start_command(update, ctx)
    assert update.effective_message.reply_text.await_count == 2
    home_card = update.effective_message.reply_text.call_args_list[1].args[0]
    assert "Asisten Inventaris Pertanian" in home_card
    assert "Total Barang" in home_card


@pytest.mark.asyncio
async def test_auto_reply_inventory_stock_query(tmp_path):
    config, db, engine = make_env(tmp_path)
    update = make_update(text="stok pupuk urea sisa berapa?")
    ctx = make_context(config, db, engine)

    await handlers.auto_reply_message(update, ctx)
    reply = update.effective_message.reply_text.call_args.args[0]
    assert "PPK-UREA-01" in reply
    assert "45 karung" in reply
    assert "Inventaris Gudang" in reply
    markup = update.effective_message.reply_text.call_args.kwargs["reply_markup"]
    btn_callbacks = [b.callback_data for row in markup.inline_keyboard for b in row]
    assert "agri:item:PPK-UREA-01" in btn_callbacks


@pytest.mark.asyncio
async def test_auto_reply_low_stock_query(tmp_path):
    config, db, engine = make_env(tmp_path)
    update = make_update(text="barang apa saja yang hampir habis?")
    ctx = make_context(config, db, engine)

    await handlers.auto_reply_message(update, ctx)
    reply = update.effective_message.reply_text.call_args.args[0]
    assert "PPK-NPK-02" in reply
    assert "BNH-JGG-02" in reply
    assert "PST-FUNG-02" in reply


@pytest.mark.asyncio
async def test_auto_reply_local_knowledge_faq(tmp_path):
    config, db, engine = make_env(tmp_path)
    update = make_update(text="bagaimana cara simpan pupuk urea supaya tidak menggumpal?")
    ctx = make_context(config, db, engine)

    await handlers.auto_reply_message(update, ctx)
    reply = update.effective_message.reply_text.call_args.args[0]
    assert "higroskopis" in reply
    assert "palet kayu" in reply
    assert "Knowledge Lokal" in reply


@pytest.mark.asyncio
async def test_admin_stock_adjustment_and_custom_faq(tmp_path):
    config, db, engine = make_env(tmp_path, admin_ids=(1001,))

    u_non = make_update(user_id=2001)
    ctx_non = make_context(config, db, engine, args=["PPK-UREA-01", "5"])
    await handlers.tambah_stok_command(u_non, ctx_non)
    assert "Akses ditolak" in u_non.effective_message.reply_text.call_args.args[0]

    u_adm = make_update(user_id=1001)
    ctx_add = make_context(config, db, engine, args=["PPK-UREA-01", "5", "Restock"])
    await handlers.tambah_stok_command(u_adm, ctx_add)
    assert "50 karung" in u_adm.effective_message.reply_text.call_args.args[0]

    ctx_faq = make_context(
        config,
        db,
        engine,
        args=[
            "Benih | Berapa suhu ideal gudang benih? | suhu benih, ruang benih | "
            "Jaga suhu ruang benih antara 18 sampai 22 derajat Celsius."
        ],
    )
    await handlers.tambah_faq_command(u_adm, ctx_faq)
    res = await engine.answer_question("berapa suhu ideal ruang benih?")
    assert "18 sampai 22" in res.text


@pytest.mark.asyncio
async def test_interactive_faq_pagination_and_quick_stock_adjust(tmp_path):
    config, db, engine = make_env(tmp_path, admin_ids=(1001,))
    ctx = make_context(config, db, engine)

    # Paginated SOP list page 1
    cb_page = make_callback_update("agri:faqlist:ALL:1", user_id=2001)
    await handlers.callback_handler(cb_page, ctx)
    text_page = cb_page.callback_query.edit_message_text.call_args.kwargs["text"]
    assert "Halaman 2 dari" in text_page

    # Non-admin blocked from quick +5 stock adjustment button
    cb_non = make_callback_update("agri:adj:PPK-UREA-01:5", user_id=2001)
    await handlers.callback_handler(cb_non, ctx)
    cb_non.callback_query.answer.assert_awaited_with("Khusus admin gudang.", show_alert=True)

    # Admin adjusts stock +5 via inline button
    cb_adm = make_callback_update("agri:adj:PPK-UREA-01:5", user_id=1001)
    await handlers.callback_handler(cb_adm, ctx)
    assert db.get_item_by_code("PPK-UREA-01").quantity == 50.0


@pytest.mark.asyncio
async def test_group_message_ignores_unmentioned_text(tmp_path):
    config, db, engine = make_env(tmp_path)
    update = make_update(text="stok urea berapa?", chat_type="group")
    ctx = make_context(config, db, engine)

    await handlers.auto_reply_message(update, ctx)
    update.effective_message.reply_text.assert_not_awaited()
