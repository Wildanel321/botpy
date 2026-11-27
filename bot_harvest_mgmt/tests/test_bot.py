"""Tests for bot_harvest_mgmt."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import handlers
from config import Config
from database import HarvestDatabase


def test_harvest_record_and_distribution(tmp_path):
    db = HarvestDatabase(tmp_path / "harvest.db")
    db.init_schema_and_seed()
    rec = db.record_harvest("BLK-A1", 1000.0, "A", 14.0, recorder_id=1001)
    assert rec.harvest_code.startswith("PAN-")
    assert rec.commodity == "Padi Inpari 32"

    updated, total_val = db.distribute_harvest(rec.harvest_code, "Koperasi", 350.0, 6000, 1001)
    assert updated.remaining_kg == 650.0
    assert total_val == 2100000

    with pytest.raises(ValueError):
        db.distribute_harvest(rec.harvest_code, "Koperasi", 900.0, 6000, 1001)


@pytest.mark.asyncio
async def test_rekap_panen_command(tmp_path):
    db = HarvestDatabase(tmp_path / "harvest.db")
    db.init_schema_and_seed()
    db.record_harvest("BLK-B1", 500.0, "B", 13.5, recorder_id=1001)
    cfg = Config("1:T", frozenset({1001}), "Coop", tmp_path / "harvest.db", tmp_path / "h.log", "INFO")

    msg = SimpleNamespace(reply_text=AsyncMock())
    u = SimpleNamespace(effective_message=msg)
    ctx = SimpleNamespace(application=SimpleNamespace(bot_data={"config": cfg, "db": db}))
    await handlers.rekap_panen_command(u, ctx)
    text = msg.reply_text.call_args.args[0]
    assert "Jagung Hibrida" in text
    assert "500 kg" in text
