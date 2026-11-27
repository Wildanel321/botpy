"""Tests for bot_lost_found."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import handlers
from config import Config
from database import LostFoundDatabase


def test_create_report_and_auto_match(tmp_path):
    db = LostFoundDatabase(tmp_path / "lf.db")
    db.init_schema()
    found = db.create_report(
        "TEMUAN", "Dompet Kulit Hitam", "Tas/Dompet", "Kantin", "Ada kartu mahasiswa", "0812", 2001
    )
    lost = db.create_report(
        "HILANG", "Dompet Kulit", "Tas/Dompet", "Parkiran", "Berisi KTP", "0813", 2002
    )
    matches = db.find_opposite_matches(lost)
    assert len(matches) == 1
    assert matches[0].report_code == found.report_code


@pytest.mark.asyncio
async def test_klaim_command_notifies_admin(tmp_path):
    db = LostFoundDatabase(tmp_path / "lf.db")
    db.init_schema()
    found = db.create_report(
        "TEMUAN", "Kunci Motor Honda", "Kunci", "Lobby", "Gantungan biru", "0812", 2001
    )
    cfg = Config("1:T", frozenset({1001}), "Posko", tmp_path / "lf.db", tmp_path / "lf.log", "INFO")
    msg = SimpleNamespace(reply_text=AsyncMock())
    u = SimpleNamespace(effective_message=msg, effective_user=SimpleNamespace(id=2002))
    bot = SimpleNamespace(send_message=AsyncMock())
    ctx = SimpleNamespace(
        args=[found.report_code, "Gantungan biru ada stiker"],
        application=SimpleNamespace(bot_data={"config": cfg, "db": db}),
        bot=bot,
    )
    await handlers.klaim_command(u, ctx)
    assert "dicatat" in msg.reply_text.call_args.args[0]
    bot.send_message.assert_awaited_once()
