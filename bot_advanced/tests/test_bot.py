"""Unit and integration tests for bot_advanced components."""

import logging
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from telegram.error import Forbidden, RetryAfter, TimedOut

from app.backup import create_backup
from app.config import Settings
from app.db.repository import DatabaseRepository
from app.handlers.admin import setrole_command
from app.handlers.dashboard import dashboard_command
from app.handlers.user import start_command
from app.logging_setup import TokenRedactionFilter
from app.queue_worker import BroadcastQueueWorker
from app.scheduler import PersistentScheduler, parse_schedule_input
from app.security import Role, get_effective_role, has_permission


def make_settings(tmp_path, superadmin_ids=(1001,)):
    return Settings(
        bot_token="987654321:ABCDefGhIJklMnOPqrSTuvWXyz123456",
        superadmin_ids=frozenset(superadmin_ids),
        database_url=f"sqlite:///{(tmp_path / 'adv.db').as_posix()}",
        timezone_name="Asia/Jakarta",
        rate_limit_per_sec=100.0,
        max_retries=2,
        retry_base_delay=0.01,
        scheduler_poll_interval=1.0,
        backup_dir=tmp_path / "backups",
        backup_retention=2,
        auto_backup_hours=0,
        log_dir=tmp_path / "logs",
        log_level="INFO",
    )


def test_rbac_and_role_assignment(tmp_path):
    settings = make_settings(tmp_path, superadmin_ids=(1001,))
    repo = DatabaseRepository(settings.database_url, tmp_path)
    repo.init_schema()
    repo.upsert_user(1001, "boss", "Boss", None, default_role="superadmin")
    repo.upsert_user(2001, "staff", "Staff", None, default_role="user")

    assert get_effective_role(1001, settings, repo) == Role.SUPERADMIN
    assert has_permission(1001, "admin.manage", settings, repo) is True
    assert has_permission(2001, "broadcast.send", settings, repo) is False

    repo.set_user_role(2001, Role.OPERATOR.value)
    assert has_permission(2001, "broadcast.send", settings, repo) is True
    assert has_permission(2001, "broadcast.schedule", settings, repo) is False


@pytest.mark.asyncio
async def test_setrole_and_dashboard_handlers(tmp_path):
    settings = make_settings(tmp_path, superadmin_ids=(1001,))
    repo = DatabaseRepository(settings.database_url, tmp_path)
    repo.init_schema()
    repo.upsert_user(2001, "target", "Target", None, default_role="user")

    bot = SimpleNamespace(send_message=AsyncMock())
    worker = BroadcastQueueWorker(bot, repo, 50.0, 2, 0.01)
    app = SimpleNamespace(
        bot_data={
            "settings": settings,
            "repo": repo,
            "worker": worker,
            "started_monotonic": time.monotonic(),
        }
    )

    msg_admin = SimpleNamespace(reply_text=AsyncMock())
    update_admin = SimpleNamespace(
        effective_user=SimpleNamespace(
            id=1001, username="boss", first_name="Boss", last_name=None, is_bot=False
        ),
        effective_message=msg_admin,
        callback_query=None,
    )
    ctx = SimpleNamespace(args=["2001", "admin"], application=app)
    await setrole_command(update_admin, ctx)
    assert "berhasil diubah menjadi 'admin'" in msg_admin.reply_text.call_args.args[0]

    msg_admin.reply_text.reset_mock()
    await dashboard_command(update_admin, ctx)
    dash_text = msg_admin.reply_text.call_args.args[0]
    assert "Dashboard Monitoring Bot Profesional" in dash_text
    assert "Database: sqlite" in dash_text


@pytest.mark.asyncio
async def test_queue_worker_media_retry_and_block_handling(tmp_path):
    settings = make_settings(tmp_path)
    repo = DatabaseRepository(settings.database_url, tmp_path)
    repo.init_schema()
    repo.upsert_user(2001, "u1", "User1", None)
    repo.upsert_user(2002, "u2", "User2", None)
    repo.upsert_user(1001, "admin", "Admin", None, default_role="superadmin")

    attempts = {"2001": 0}

    async def fake_send_photo(chat_id, photo, caption=None):
        if chat_id == 2001:
            attempts["2001"] += 1
            if attempts["2001"] == 1:
                raise TimedOut("temporary timeout")
        elif chat_id == 2002:
            raise Forbidden("blocked")

    bot = SimpleNamespace(
        send_photo=AsyncMock(side_effect=fake_send_photo),
        send_message=AsyncMock(),
    )
    worker = BroadcastQueueWorker(bot, repo, 100.0, max_retries=2, retry_base_delay=0.01)
    job = repo.create_broadcast_job(
        created_by=1001,
        media_type="photo",
        file_id="FILE_PHOTO_123",
        text_content="Promo baru",
        audience="all",
        status="queued",
    )

    await worker.process_job(job.id)
    done = repo.get_job(job.id)
    assert done.status == "completed"
    assert done.sent_count == 2  # 2001 + 1001 succeeded
    assert done.blocked_count == 1  # 2002 blocked
    assert done.retried_count == 1
    assert repo.get_user(2002).is_active is False


@pytest.mark.asyncio
async def test_scheduler_dispatches_due_job(tmp_path):
    settings = make_settings(tmp_path)
    repo = DatabaseRepository(settings.database_url, tmp_path)
    repo.init_schema()
    bot = SimpleNamespace(send_message=AsyncMock())
    worker = BroadcastQueueWorker(bot, repo, 50.0, 2, 0.01)
    scheduler = PersistentScheduler(settings, repo, worker)

    past_utc = (datetime.now(timezone.utc) - timedelta(minutes=1)).strftime(
        "%Y-%m-%d %H:%M:%S"
    )
    job = repo.create_broadcast_job(
        created_by=1001,
        media_type="text",
        file_id=None,
        text_content="Pesan terjadwal",
        audience="all",
        status="scheduled",
        scheduled_at=past_utc,
    )

    count = await scheduler.dispatch_due_jobs()
    assert count == 1
    assert repo.get_job(job.id).status == "queued"
    assert worker.queue_depth() == 1


def test_backup_creation_and_retention(tmp_path):
    settings = make_settings(tmp_path)
    repo = DatabaseRepository(settings.database_url, tmp_path)
    repo.init_schema()
    repo.upsert_user(1001, "boss", "Boss", None)

    r1 = create_backup(settings, repo)
    r2 = create_backup(settings, repo)
    r3 = create_backup(settings, repo)
    assert r3.file_path.exists()
    assert r3.size_bytes > 0
    gz_files = list(settings.backup_dir.glob("backup_*.gz"))
    assert len(gz_files) == 2


def test_token_redaction_filter():
    secret = "987654321:ABCDefGhIJklMnOPqrSTuvWXyz123456"
    flt = TokenRedactionFilter(secret_token=secret)
    record = logging.LogRecord(
        name="test",
        level=logging.ERROR,
        pathname=__file__,
        lineno=1,
        msg=f"Request failed on https://api.telegram.org/bot{secret}/getUpdates",
        args=(),
        exc_info=None,
    )
    flt.filter(record)
    assert secret not in record.msg
    assert "[REDACTED_TOKEN]" in record.msg


def test_parse_schedule_input_rejects_past(tmp_path):
    settings = make_settings(tmp_path)
    with pytest.raises(ValueError):
        parse_schedule_input("2020-01-01 10:00", settings.tz)
