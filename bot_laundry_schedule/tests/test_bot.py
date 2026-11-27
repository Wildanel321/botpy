"""Tests for bot_laundry_schedule."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import handlers
from config import Config
from database import ScheduleDatabase


def test_registration_slot_capacity_and_booking(tmp_path):
    db = ScheduleDatabase(tmp_path / "sched.db", slot_capacity_kg=10.0)
    db.init_schema()
    c = db.upsert_customer(2001, "Dina", "0811223344", "Jl. Anggrek 3")
    b1 = db.create_booking(c, "REG", 7.0, "2026-12-01", "PAGI")
    assert b1.total_price == 49000
    assert db.get_slot_used_kg("2026-12-01", "PAGI") == 7.0

    with pytest.raises(ValueError):
        db.create_booking(c, "REG", 5.0, "2026-12-01", "PAGI")


@pytest.mark.asyncio
async def test_admin_status_update_notifies_customer(tmp_path):
    db = ScheduleDatabase(tmp_path / "sched.db", slot_capacity_kg=50.0)
    db.init_schema()
    c = db.upsert_customer(2001, "Dina", "0811223344", "Jl. Anggrek 3")
    b = db.create_booking(c, "KILAT", 3.0, "2026-12-01", "SIANG")
    cfg = Config("1:TEST", frozenset({1001}), "Laundry", 50.0, tmp_path / "sched.db", tmp_path / "l.log", "INFO")

    q = SimpleNamespace(data=f"lks:adm:{b.booking_code}:Selesai", answer=AsyncMock())
    u = SimpleNamespace(callback_query=q, effective_user=SimpleNamespace(id=1001))
    bot = SimpleNamespace(send_message=AsyncMock())
    ctx = SimpleNamespace(application=SimpleNamespace(bot_data={"config": cfg, "db": db}), bot=bot)

    await handlers.callback_router(u, ctx)
    assert db.get_booking(b.booking_code).status == "Selesai"
    bot.send_message.assert_awaited_once()
