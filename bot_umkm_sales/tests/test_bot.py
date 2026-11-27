"""Tests for bot_umkm_sales."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import handlers
from config import Config
from database import SalesDatabase


def test_sales_profit_recap_and_void(tmp_path):
    db = SalesDatabase(tmp_path / "sales.db")
    db.init_schema_and_seed()
    sale = db.record_sale("KRI-01", 4, "QRIS", cashier_id=1001)
    assert sale.revenue == 60000
    assert sale.profit == 24000
    assert db.get_product("KRI-01").stock == 46

    recap = db.get_recap(days=1)
    assert recap["revenue"] == 60000
    assert recap["profit"] == 24000

    voided = db.void_sale(sale.trx_code)
    assert voided.is_voided is True
    assert db.get_product("KRI-01").stock == 50


@pytest.mark.asyncio
async def test_rekap_command(tmp_path):
    db = SalesDatabase(tmp_path / "sales.db")
    db.init_schema_and_seed()
    db.record_sale("KOP-02", 2, "Tunai", cashier_id=1001)
    cfg = Config("1:T", frozenset({1001}), "UMKM", tmp_path / "sales.db", tmp_path / "s.log", "INFO")
    msg = SimpleNamespace(reply_text=AsyncMock())
    u = SimpleNamespace(effective_message=msg)
    ctx = SimpleNamespace(args=["7"], application=SimpleNamespace(bot_data={"config": cfg, "db": db}))
    await handlers.rekap_command(u, ctx)
    text = msg.reply_text.call_args.args[0]
    assert "Rp 70.000" in text
    assert "Kopi Robusta" in text
