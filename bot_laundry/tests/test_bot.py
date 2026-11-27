"""Unit and integration tests for bot_laundry."""

from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import unquote

import pytest

import handlers
from config import Config, normalize_wa_number
from database import LaundryDatabase
from qris_helper import get_qris_image_bytes
from ui import build_wa_order_url


def make_env(tmp_path, admin_ids=(1001,), qris_string=""):
    config = Config(
        bot_token="333444:TEST_LAUNDRY",
        admin_ids=frozenset(admin_ids),
        laundry_name="Laundry Test",
        laundry_address="Jl. Mawar No. 1",
        laundry_hours="08:00 - 20:00",
        admin_wa_number="6281234567890",
        qris_image_path=tmp_path / "assets" / "qris_static.png",
        qris_string=qris_string,
        qris_merchant_name="Laundry Test Merchant",
        db_path=tmp_path / "laundry.db",
        log_path=tmp_path / "laundry.log",
        log_level="INFO",
    )
    db = LaundryDatabase(config.db_path)
    db.init_schema_and_seed()
    return config, db


def make_context(config, db, args=None, user_data=None):
    app = SimpleNamespace(bot_data={"config": config, "db": db})
    bot = SimpleNamespace(send_message=AsyncMock(), send_photo=AsyncMock())
    return SimpleNamespace(
        args=args or [],
        application=app,
        bot=bot,
        user_data=user_data if user_data is not None else {},
    )


def test_normalize_wa_number():
    assert normalize_wa_number("0812-3456-7890") == "6281234567890"
    assert normalize_wa_number("+62 812 3456 7890") == "6281234567890"
    with pytest.raises(ValueError):
        normalize_wa_number("123")


def test_create_order_and_wa_link(tmp_path):
    config, db = make_env(tmp_path)
    svc = db.get_service("CKR")
    order = db.create_order(
        user_id=2001,
        username="rina",
        customer_name="Rina",
        service=svc,
        quantity=3.0,
        delivery_mode="Antar-Jemput Kurir",
        address="Jl. Kenanga No. 5",
    )
    assert order.order_code.startswith("LDR-")
    assert order.total_price == 21000

    wa_url = build_wa_order_url(config, order)
    assert wa_url.startswith("https://wa.me/6281234567890?text=")
    decoded = unquote(wa_url)
    assert order.order_code in decoded
    assert "Cuci Komplit Reguler" in decoded
    assert "Rp 21.000" in decoded
    assert "Jl. Kenanga No. 5" in decoded


def test_qris_static_image_generation_and_custom_file(tmp_path):
    config, _ = make_env(tmp_path)
    demo_bytes, is_demo = get_qris_image_bytes(config)
    assert is_demo is True
    assert demo_bytes[:8] == b"\x89PNG\r\n\x1a\n"

    # Real QRIS string produces non-demo PNG
    config_str, _ = make_env(tmp_path, qris_string="00020101021126610014ID.CO.QRIS.WWW")
    qr_bytes, is_demo_str = get_qris_image_bytes(config_str)
    assert is_demo_str is False
    assert qr_bytes[:8] == b"\x89PNG\r\n\x1a\n"

    # Real image file on disk takes top priority
    config.qris_image_path.parent.mkdir(parents=True, exist_ok=True)
    config.qris_image_path.write_bytes(b"FAKE_PNG_BYTES")
    file_bytes, is_demo_file = get_qris_image_bytes(config)
    assert is_demo_file is False
    assert file_bytes == b"FAKE_PNG_BYTES"


@pytest.mark.asyncio
async def test_qris_command_sends_photo_with_wa_button(tmp_path):
    config, db = make_env(tmp_path)
    svc = db.get_service("CKX")
    order = db.create_order(
        user_id=2001,
        username="budi",
        customer_name="Budi",
        service=svc,
        quantity=2.0,
        delivery_mode="Drop-off ke Outlet",
        address="-",
    )
    msg = SimpleNamespace(reply_photo=AsyncMock())
    update = SimpleNamespace(effective_message=msg)
    ctx = make_context(config, db, args=[order.order_code])

    await handlers.qris_command(update, ctx)
    msg.reply_photo.assert_awaited_once()
    caption = msg.reply_photo.call_args.kwargs["caption"]
    assert order.order_code in caption
    assert "Rp 24.000" in caption
    markup = msg.reply_photo.call_args.kwargs["reply_markup"]
    urls = [b.url for row in markup.inline_keyboard for b in row if b.url]
    assert any(u.startswith("https://wa.me/6281234567890") for u in urls)


@pytest.mark.asyncio
async def test_admin_callback_updates_status_and_notifies_customer(tmp_path):
    config, db = make_env(tmp_path, admin_ids=(1001,))
    svc = db.get_service("CKR")
    order = db.create_order(
        user_id=2001,
        username="ani",
        customer_name="Ani",
        service=svc,
        quantity=4.0,
        delivery_mode="Drop-off ke Outlet",
        address="-",
    )
    query = SimpleNamespace(
        data=f"ldr:adm:{order.order_code}:pay_paid",
        answer=AsyncMock(),
        edit_message_text=AsyncMock(),
    )
    update = SimpleNamespace(
        callback_query=query,
        effective_user=SimpleNamespace(id=1001, first_name="Admin"),
    )
    ctx = make_context(config, db)

    await handlers.callback_router(update, ctx)
    updated = db.get_order_by_code(order.order_code)
    assert updated.payment_status == "Lunas"
    ctx.bot.send_message.assert_awaited_once()
    assert ctx.bot.send_message.call_args.kwargs["chat_id"] == 2001
