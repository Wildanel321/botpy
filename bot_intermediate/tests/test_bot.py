"""Unit tests for bot_intermediate database, validators, and handlers."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from telegram.error import Forbidden

import handlers
from config import Config
from database import Database


def make_env(tmp_path, admin_ids=(1001,)):
    db = Database(tmp_path / "test.db")
    db.init_schema()
    config = Config(
        bot_token="12345:TEST_TOKEN",
        admin_ids=frozenset(admin_ids),
        db_path=tmp_path / "test.db",
        log_path=tmp_path / "test.log",
        log_level="INFO",
    )
    return config, db


def make_update(user_id=2001, username="user1", first_name="Siti", reply_to=None):
    status_msg = SimpleNamespace(edit_text=AsyncMock())
    message = SimpleNamespace(
        reply_text=AsyncMock(return_value=status_msg),
        reply_to_message=reply_to,
    )
    user = SimpleNamespace(
        id=user_id,
        username=username,
        first_name=first_name,
        last_name=None,
        is_bot=False,
    )
    return SimpleNamespace(effective_message=message, effective_user=user), status_msg


def make_context(config, db, args=None, send_side_effect=None):
    bot = SimpleNamespace(send_message=AsyncMock(side_effect=send_side_effect))
    app = SimpleNamespace(bot_data={"config": config, "db": db})
    return SimpleNamespace(args=args or [], bot=bot, application=app, error=None)


@pytest.mark.asyncio
async def test_start_registers_user_and_profile_works(tmp_path):
    config, db = make_env(tmp_path)
    update, _ = make_update(user_id=2001, username="siti", first_name="Siti")
    ctx = make_context(config, db)

    await handlers.start_command(update, ctx)
    reply_start = update.effective_message.reply_text.call_args.args[0]
    assert "berhasil didaftarkan" in reply_start

    update.effective_message.reply_text.reset_mock()
    await handlers.profile_command(update, ctx)
    reply_profile = update.effective_message.reply_text.call_args.args[0]
    assert "User ID: 2001" in reply_profile
    assert "@siti" in reply_profile


@pytest.mark.asyncio
async def test_profile_rejects_unregistered_user(tmp_path):
    config, db = make_env(tmp_path)
    update, _ = make_update(user_id=9999)
    ctx = make_context(config, db)

    await handlers.profile_command(update, ctx)
    reply = update.effective_message.reply_text.call_args.args[0]
    assert "belum terdaftar" in reply


@pytest.mark.asyncio
async def test_stats_requires_admin(tmp_path):
    config, db = make_env(tmp_path, admin_ids=(1001,))
    db.upsert_user(2001, "nonadmin", "Budi", None, role="user")

    update_user, _ = make_update(user_id=2001)
    ctx = make_context(config, db)
    await handlers.stats_command(update_user, ctx)
    assert "Akses ditolak" in update_user.effective_message.reply_text.call_args.args[0]

    update_admin, _ = make_update(user_id=1001)
    await handlers.stats_command(update_admin, ctx)
    stats_reply = update_admin.effective_message.reply_text.call_args.args[0]
    assert "Total pengguna terdaftar: 1" in stats_reply


@pytest.mark.asyncio
async def test_broadcast_sends_and_deactivates_blocked_users(tmp_path):
    config, db = make_env(tmp_path, admin_ids=(1001,))
    db.upsert_user(2001, "okuser", "Ani", None, role="user")
    db.upsert_user(2002, "blocked", "Doni", None, role="user")

    async def fake_send(chat_id, text):
        if chat_id == 2002:
            raise Forbidden("Bot was blocked by the user")

    update_admin, status_msg = make_update(user_id=1001)
    ctx = make_context(config, db, args=["Halo", "semua"], send_side_effect=fake_send)

    await handlers.broadcast_command(update_admin, ctx)

    final_summary = status_msg.edit_text.call_args.args[0]
    assert "Berhasil terkirim: 1" in final_summary
    assert "Dinonaktifkan (blokir bot): 1" in final_summary
    assert db.get_user(2002).is_active is False
    assert db.get_user(2001).is_active is True
