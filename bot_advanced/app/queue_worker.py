"""Asynchronous broadcast delivery queue with rate limiting and exponential retry."""

import asyncio
import logging
import time
from typing import Optional

from telegram import Bot
from telegram.error import (
    BadRequest,
    Forbidden,
    NetworkError,
    RetryAfter,
    TelegramError,
    TimedOut,
)

from app.db.repository import BroadcastJob, DatabaseRepository, utc_now

logger = logging.getLogger("bot_advanced.queue")


class RateLimiter:
    """Fixed-interval token pacer that guarantees throughput stays under rate limit."""

    def __init__(self, rate_per_sec: float) -> None:
        self.min_interval = 1.0 / max(rate_per_sec, 0.1)
        self._last_tick = 0.0
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        async with self._lock:
            now = time.monotonic()
            elapsed = now - self._last_tick
            if elapsed < self.min_interval:
                await asyncio.sleep(self.min_interval - elapsed)
            self._last_tick = time.monotonic()


class BroadcastQueueWorker:
    """Background worker consuming broadcast job IDs from an asyncio Queue."""

    def __init__(
        self,
        bot: Bot,
        repo: DatabaseRepository,
        rate_limit_per_sec: float,
        max_retries: int,
        retry_base_delay: float,
    ) -> None:
        self.bot = bot
        self.repo = repo
        self.limiter = RateLimiter(rate_limit_per_sec)
        self.max_retries = max_retries
        self.retry_base_delay = retry_base_delay
        self.queue: asyncio.Queue[int] = asyncio.Queue()
        self.current_job_id: Optional[int] = None
        self._task: Optional[asyncio.Task[None]] = None
        self._stopping = False

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._stopping = False
            self._task = asyncio.create_task(self._run_loop(), name="broadcast-worker")
            # Re-enqueue jobs that remained queued before a restart.
            for job in self.repo.fetch_queued_jobs():
                self.queue.put_nowait(job.id)

    async def stop(self) -> None:
        self._stopping = True
        if self._task and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def enqueue(self, job_id: int) -> int:
        await self.queue.put(job_id)
        return self.queue.qsize()

    def queue_depth(self) -> int:
        return self.queue.qsize()

    async def _run_loop(self) -> None:
        logger.info("BroadcastQueueWorker aktif.")
        while not self._stopping:
            try:
                job_id = await self.queue.get()
                self.current_job_id = job_id
                try:
                    await self.process_job(job_id)
                except Exception as exc:
                    logger.exception("Error saat memproses job #%s: %s", job_id, exc)
                    self.repo.mark_job_status(job_id, "failed", finished_at=utc_now())
                finally:
                    self.current_job_id = None
                    self.queue.task_done()
            except asyncio.CancelledError:
                break

    async def process_job(self, job_id: int) -> None:
        """Deliver a single broadcast job to all resolved recipients."""
        job = self.repo.get_job(job_id)
        if job is None or job.status == "cancelled":
            return

        targets = self.repo.get_target_user_ids(job.audience)
        self.repo.mark_job_status(
            job_id,
            "running",
            total_targets=len(targets),
            started_at=utc_now(),
        )
        logger.info(
            "Memulai job #%s (type=%s, audience=%s, targets=%d)",
            job.id,
            job.media_type,
            job.audience,
            len(targets),
        )

        for uid in targets:
            if self._stopping:
                break
            await self.limiter.acquire()
            await self._deliver_with_retry(job, uid)

        self.repo.mark_job_status(job_id, "completed", finished_at=utc_now())
        updated = self.repo.get_job(job_id)
        if updated:
            await self._notify_creator(updated)

    async def _send_media(self, job: BroadcastJob, chat_id: int) -> None:
        caption = job.text_content or None
        if job.media_type == "text":
            await self.bot.send_message(chat_id=chat_id, text=job.text_content)
        elif job.media_type == "photo":
            await self.bot.send_photo(
                chat_id=chat_id, photo=job.file_id, caption=caption
            )
        elif job.media_type == "video":
            await self.bot.send_video(
                chat_id=chat_id, video=job.file_id, caption=caption
            )
        elif job.media_type == "document":
            await self.bot.send_document(
                chat_id=chat_id, document=job.file_id, caption=caption
            )
        else:
            raise ValueError(f"Tipe media tidak didukung: {job.media_type}")

    async def _deliver_with_retry(self, job: BroadcastJob, chat_id: int) -> None:
        attempts = 0
        while True:
            attempts += 1
            try:
                await self._send_media(job, chat_id)
                self.repo.update_job_counters(job.id, sent_delta=1)
                self.repo.record_delivery(job.id, chat_id, "sent", attempts)
                return
            except RetryAfter as exc:
                self.repo.update_job_counters(job.id, retried_delta=1)
                wait_s = float(exc.retry_after) + 0.5
                logger.warning(
                    "Job #%s RetryAfter %.1fs untuk user %s", job.id, wait_s, chat_id
                )
                if attempts > self.max_retries:
                    self.repo.update_job_counters(job.id, failed_delta=1)
                    self.repo.record_delivery(
                        job.id, chat_id, "failed", attempts, f"RetryAfter: {exc}"
                    )
                    return
                await asyncio.sleep(wait_s)
            except (TimedOut, NetworkError) as exc:
                if attempts > self.max_retries:
                    self.repo.update_job_counters(job.id, failed_delta=1)
                    self.repo.record_delivery(
                        job.id, chat_id, "failed", attempts, f"Network: {exc}"
                    )
                    return
                self.repo.update_job_counters(job.id, retried_delta=1)
                backoff = self.retry_base_delay * (2 ** (attempts - 1))
                await asyncio.sleep(backoff)
            except Forbidden as exc:
                self.repo.set_user_active(chat_id, False)
                self.repo.update_job_counters(
                    job.id, failed_delta=1, blocked_delta=1
                )
                self.repo.record_delivery(
                    job.id, chat_id, "blocked", attempts, str(exc)
                )
                return
            except (BadRequest, TelegramError) as exc:
                self.repo.update_job_counters(job.id, failed_delta=1)
                self.repo.record_delivery(
                    job.id, chat_id, "failed", attempts, str(exc)
                )
                return

    async def _notify_creator(self, job: BroadcastJob) -> None:
        total = job.total_targets
        rate = round((job.sent_count / total) * 100, 1) if total > 0 else 0.0
        summary = (
            f"Laporan Broadcast Job #{job.id} Selesai\n"
            f"- Tipe: {job.media_type} | Target: {job.audience}\n"
            f"- Total penerima: {total}\n"
            f"- Berhasil: {job.sent_count} ({rate}%)\n"
            f"- Gagal: {job.failed_count} (Blokir: {job.blocked_count})\n"
            f"- Retry dilakukan: {job.retried_count}"
        )
        try:
            await self.bot.send_message(chat_id=job.created_by, text=summary)
        except TelegramError as exc:
            logger.warning("Gagal mengirim ringkasan job #%s: %s", job.id, exc)


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
