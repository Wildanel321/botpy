"""Tests for bot_waste_mgmt."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import handlers
from config import Config
from database import WasteDatabase


def test_member_deposit_and_confirm_credits_balance(tmp_path):
    db = WasteDatabase(tmp_path / "waste.db")
    db.init_schema_and_seed()
    m = db.upsert_member(2001, "Sari", "RT 04 / RW 02")
    dep = db.create_deposit(m, "PLS", 4.0, "Antar Sendiri")
    assert dep.value_rp == 14000
    assert dep.points_earned == 40

    done = db.confirm_deposit(dep.deposit_code, actual_kg=5.0)
    assert done.status == "Selesai"
    assert done.value_rp == 17500
    updated_m = db.get_member(2001)
    assert updated_m.balance_rp == 17500
    assert updated_m.points == 50
    assert updated_m.total_kg == 5.0


@pytest.mark.asyncio
async def test_admin_confirm_callback_notifies_member(tmp_path):
    db = WasteDatabase(tmp_path / "waste.db")
    db.init_schema_and_seed()
    m = db.upsert_member(2001, "Sari", "RT 04")
    dep = db.create_deposit(m, "LGM", 2.0, "Jemput Petugas")
    cfg = Config("1:T", frozenset({1001}), "Bank Sampah", tmp_path / "waste.db", tmp_path / "w.log", "INFO")

    q = SimpleNamespace(
        data=f"smp:adm_ok:{dep.deposit_code}",
        answer=AsyncMock(),
        edit_message_text=AsyncMock(),
    )
    u = SimpleNamespace(callback_query=q, effective_user=SimpleNamespace(id=1001))
    bot = SimpleNamespace(send_message=AsyncMock())
    ctx = SimpleNamespace(application=SimpleNamespace(bot_data={"config": cfg, "db": db}), bot=bot)

    await handlers.callback_router(u, ctx)
    assert db.get_member(2001).balance_rp == 19000
    bot.send_message.assert_awaited_once()
