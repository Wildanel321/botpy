"""Unit tests for bot_beginner handlers and configuration."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

import bot as beginner_bot


def make_update(text: str = "", first_name: str = "Budi"):
    message = SimpleNamespace(
        text=text,
        reply_text=AsyncMock(),
    )
    user = SimpleNamespace(first_name=first_name)
    return SimpleNamespace(effective_message=message, effective_user=user)


def make_context(args=None):
    bot_user = SimpleNamespace(
        first_name="Beginner Test Bot",
        username="beginner_test_bot",
        id=123456789,
    )
    bot = SimpleNamespace(get_me=AsyncMock(return_value=bot_user))
    return SimpleNamespace(args=args or [], bot=bot, error=None)


@pytest.mark.asyncio
async def test_start_command():
    update = make_update(first_name="Andi")
    context = make_context()

    await beginner_bot.start_command(update, context)

    update.effective_message.reply_text.assert_awaited_once()
    reply = update.effective_message.reply_text.call_args.args[0]
    assert "Halo, Andi!" in reply
    assert "/help" in reply


@pytest.mark.asyncio
async def test_help_command():
    update = make_update()
    context = make_context()

    await beginner_bot.help_command(update, context)

    reply = update.effective_message.reply_text.call_args.args[0]
    for cmd in ("/start", "/help", "/info", "/echo"):
        assert cmd in reply


@pytest.mark.asyncio
async def test_info_command():
    update = make_update()
    context = make_context()

    await beginner_bot.info_command(update, context)

    context.bot.get_me.assert_awaited_once()
    reply = update.effective_message.reply_text.call_args.args[0]
    assert "@beginner_test_bot" in reply
    assert "Long Polling" in reply


@pytest.mark.asyncio
async def test_echo_command_with_args():
    update = make_update()
    context = make_context(args=["Halo", "Dunia"])

    await beginner_bot.echo_command(update, context)

    update.effective_message.reply_text.assert_awaited_once_with("Halo Dunia")


@pytest.mark.asyncio
async def test_echo_command_without_args():
    update = make_update()
    context = make_context(args=[])

    await beginner_bot.echo_command(update, context)

    reply = update.effective_message.reply_text.call_args.args[0]
    assert "Format penggunaan: /echo" in reply


@pytest.mark.asyncio
async def test_echo_plain_text():
    update = make_update(text="Tes pesan biasa")
    context = make_context()

    await beginner_bot.echo_text_message(update, context)

    update.effective_message.reply_text.assert_awaited_once_with("Echo: Tes pesan biasa")


def test_load_token_missing(monkeypatch, tmp_path):
    monkeypatch.setenv("BOT_TOKEN", "")
    monkeypatch.setattr(beginner_bot, "__file__", str(tmp_path / "bot.py"))

    with pytest.raises(RuntimeError):
        beginner_bot.load_token()
