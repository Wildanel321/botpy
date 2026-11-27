"""Persistent broadcast scheduler and periodic backup runner."""

import asyncio
import logging
from datetime import datetime, timezone
from typing import Optional

from app.backup import create_backup
from app.db.repository import DatabaseRepository, utc_now
from app.queue_worker import BroadcastQueueWorker

logger = logging.getLogger("bot_advanced.scheduler")


class PersistentScheduler:
    """Polls database for due scheduled broadcasts and triggers periodic backups."""

    def __init__(
        self,
        settings,
        repo: DatabaseRepository,
        worker: BroadcastQueueWorker,
    ) -> None:
        self.settings = settings
        self.repo = repo
        self.worker = worker
        self._poll_task: Optional[asyncio.Task[None]] = None
        self._backup_task: Optional[asyncio.Task[None]] = None
        self._stopping = False

    def start(self) -> None:
        self._stopping = False
        if self._poll_task is None or self._poll_task.done():
            self._poll_task = asyncio.create_task(
                self._poll_loop(), name="broadcast-scheduler"
            )
        if self.settings.auto_backup_hours > 0 and (
            self._backup_task is None or self._backup_task.done()
        ):
            self._backup_task = asyncio.create_task(
                self._backup_loop(), name="auto-backup"
            )

    async def stop(self) -> None:
        self._stopping = True
        for task in (self._poll_task, self._backup_task):
            if task and not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

    async def dispatch_due_jobs(self) -> int:
        """Promote scheduled jobs whose scheduled_at <= current UTC into queue."""
        due_jobs = self.repo.fetch_due_scheduled_jobs(utc_now())
        dispatched = 0
        for job in due_jobs:
            self.repo.mark_job_status(job.id, "queued")
            await self.worker.enqueue(job.id)
            dispatched += 1
            logger.info("Scheduled job #%s dipindahkan ke antrean.", job.id)
        return dispatched

    async def _poll_loop(self) -> None:
        logger.info(
            "PersistentScheduler aktif (interval=%.1fs).",
            self.settings.scheduler_poll_interval,
        )
        while not self._stopping:
            try:
                await self.dispatch_due_jobs()
            except Exception as exc:
                logger.exception("Error pada scheduler poll: %s", exc)
            try:
                await asyncio.sleep(self.settings.scheduler_poll_interval)
            except asyncio.CancelledError:
                break

    async def _backup_loop(self) -> None:
        interval_seconds = self.settings.auto_backup_hours * 3600
        while not self._stopping:
            try:
                await asyncio.sleep(interval_seconds)
                result = create_backup(self.settings, self.repo)
                logger.info("Auto-backup tersimpan: %s", result.file_path.name)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.exception("Gagal menjalankan auto-backup: %s", exc)


def parse_schedule_input(raw: str, tz) -> datetime:
    """Parse 'YYYY-MM-DD HH:MM' in local timezone and return UTC naive-formatted timestamp."""
    cleaned = raw.strip()
    dt_local = datetime.strptime(cleaned, "%Y-%m-%d %H:%M").replace(tzinfo=tz)
    dt_utc = dt_local.astimezone(timezone.utc)
    if dt_utc <= datetime.now(timezone.utc):
        raise ValueError("Waktu jadwal harus berada di masa depan.")
    return dt_utc


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
