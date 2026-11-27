"""Tests for bot_elec_inventory."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import handlers
from config import Config
from database import ElecDatabase


def test_serial_unit_lifecycle(tmp_path):
    db = ElecDatabase(tmp_path / "elec.db")
    db.init_schema_and_seed()
    dev, unit = db.add_unit("ELC-LPT-01", "SN-LNV-NEW-01", actor_id=1001)
    assert dev.stock == 5
    assert unit.status == "Tersedia"

    dev2, unit2 = db.update_unit_status("SN-LNV-NEW-01", "Dipinjam", "Divisi IT", actor_id=1001)
    assert dev2.stock == 4
    assert unit2.holder == "Divisi IT"


@pytest.mark.asyncio
async def test_cek_sn_command(tmp_path):
    db = ElecDatabase(tmp_path / "elec.db")
    db.init_schema_and_seed()
    cfg = Config("1:T", frozenset({1001}), "Gudang", tmp_path / "elec.db", tmp_path / "e.log", "INFO")
    msg = SimpleNamespace(reply_text=AsyncMock())
    u = SimpleNamespace(effective_message=msg)
    ctx = SimpleNamespace(args=["SN-LNV-2026-001"], application=SimpleNamespace(bot_data={"config": cfg, "db": db}))
    await handlers.cek_sn_command(u, ctx)
    text = msg.reply_text.call_args.args[0]
    assert "SN-LNV-2026-001" in text
    assert "ThinkPad L14" in text
