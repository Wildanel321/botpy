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


def make_context(config, db, engine, args=None):
    app = SimpleNamespace(
        bot_data={"config": config, "db": db, "engine": engine}
    )
    bot = SimpleNamespace(id=999999, username="agri_test_bot")
    return SimpleNamespace(args=args or [], application=app, bot=bot)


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

    # Non-admin must be rejected
    u_non = make_update(user_id=2001)
    ctx_non = make_context(config, db, engine, args=["PPK-UREA-01", "5"])
    await handlers.tambah_stok_command(u_non, ctx_non)
    assert "Akses ditolak" in u_non.effective_message.reply_text.call_args.args[0]

    # Admin adds stock
    u_adm = make_update(user_id=1001)
    ctx_add = make_context(config, db, engine, args=["PPK-UREA-01", "5", "Restock"])
    await handlers.tambah_stok_command(u_adm, ctx_add)
    assert "50 karung" in u_adm.effective_message.reply_text.call_args.args[0]

    # Admin adds custom FAQ and engine immediately finds it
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
async def test_group_message_ignores_unmentioned_text(tmp_path):
    config, db, engine = make_env(tmp_path)
    update = make_update(text="stok urea berapa?", chat_type="group")
    ctx = make_context(config, db, engine)

    await handlers.auto_reply_message(update, ctx)
    update.effective_message.reply_text.assert_not_awaited()
