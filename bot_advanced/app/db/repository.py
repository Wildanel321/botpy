"""Dual-backend repository supporting SQLite and PostgreSQL via DATABASE_URL."""

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

try:
    import psycopg
    from psycopg.rows import dict_row
except ImportError:
    psycopg = None
    dict_row = None


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


@dataclass(frozen=True)
class UserRecord:
    user_id: int
    username: Optional[str]
    first_name: str
    last_name: Optional[str]
    role: str
    is_active: bool
    registered_at: str
    last_seen_at: str
    interaction_count: int


@dataclass(frozen=True)
class BroadcastJob:
    id: int
    created_by: int
    media_type: str
    file_id: Optional[str]
    text_content: str
    audience: str
    status: str
    scheduled_at: Optional[str]
    created_at: str
    started_at: Optional[str]
    finished_at: Optional[str]
    total_targets: int
    sent_count: int
    failed_count: int
    blocked_count: int
    retried_count: int


class DatabaseRepository:
    """Unified repository abstracting SQLite and PostgreSQL differences."""

    def __init__(self, database_url: str, base_dir: Path) -> None:
        self.database_url = database_url
        self.base_dir = base_dir
        if database_url.startswith("sqlite:///"):
            raw_path = database_url.removeprefix("sqlite:///")
            path_obj = Path(raw_path)
            self.sqlite_path = (
                path_obj if path_obj.is_absolute() else base_dir / path_obj
            )
            self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
            self.backend_name = "sqlite"
            self._ph = "?"
        elif database_url.startswith(("postgresql://", "postgres://")):
            if psycopg is None:
                raise RuntimeError(
                    "Paket psycopg belum terpasang. Jalankan: pip install psycopg[binary]"
                )
            self.sqlite_path = None
            self.backend_name = "postgresql"
            self._ph = "%s"
        else:
            raise ValueError(
                "DATABASE_URL harus diawali 'sqlite:///' atau 'postgresql://'."
            )

    @contextmanager
    def _connect(self) -> Iterator[Any]:
        if self.backend_name == "sqlite":
            conn = sqlite3.connect(self.sqlite_path, timeout=20.0)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA foreign_keys=ON;")
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()
        else:
            conn = psycopg.connect(self.database_url, row_factory=dict_row)
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def _sql(self, query: str) -> str:
        return query.replace("?", self._ph)

    def init_schema(self) -> None:
        """Initialize tables for the configured database backend."""
        id_col = (
            "INTEGER PRIMARY KEY AUTOINCREMENT"
            if self.backend_name == "sqlite"
            else "BIGSERIAL PRIMARY KEY"
        )
        statements = [
            f"""
            CREATE TABLE IF NOT EXISTS users (
                user_id BIGINT PRIMARY KEY,
                username TEXT,
                first_name TEXT NOT NULL,
                last_name TEXT,
                role TEXT NOT NULL DEFAULT 'user',
                is_active INTEGER NOT NULL DEFAULT 1,
                registered_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL,
                interaction_count INTEGER NOT NULL DEFAULT 0
            )
            """,
            f"""
            CREATE TABLE IF NOT EXISTS broadcast_jobs (
                id {id_col},
                created_by BIGINT NOT NULL,
                media_type TEXT NOT NULL,
                file_id TEXT,
                text_content TEXT NOT NULL,
                audience TEXT NOT NULL DEFAULT 'all',
                status TEXT NOT NULL DEFAULT 'queued',
                scheduled_at TEXT,
                created_at TEXT NOT NULL,
                started_at TEXT,
                finished_at TEXT,
                total_targets INTEGER NOT NULL DEFAULT 0,
                sent_count INTEGER NOT NULL DEFAULT 0,
                failed_count INTEGER NOT NULL DEFAULT 0,
                blocked_count INTEGER NOT NULL DEFAULT 0,
                retried_count INTEGER NOT NULL DEFAULT 0
            )
            """,
            f"""
            CREATE TABLE IF NOT EXISTS broadcast_delivery_logs (
                id {id_col},
                job_id BIGINT NOT NULL,
                user_id BIGINT NOT NULL,
                status TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 1,
                error_detail TEXT,
                created_at TEXT NOT NULL
            )
            """,
            f"""
            CREATE TABLE IF NOT EXISTS audit_logs (
                id {id_col},
                user_id BIGINT,
                event TEXT NOT NULL,
                detail TEXT,
                created_at TEXT NOT NULL
            )
            """,
            f"""
            CREATE TABLE IF NOT EXISTS backup_logs (
                id {id_col},
                file_name TEXT NOT NULL,
                size_bytes BIGINT NOT NULL,
                sha256 TEXT NOT NULL,
                backend TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """,
        ]
        with self._connect() as conn:
            for stmt in statements:
                conn.execute(stmt)

    def upsert_user(
        self,
        user_id: int,
        username: Optional[str],
        first_name: str,
        last_name: Optional[str],
        default_role: str = "user",
    ) -> tuple[UserRecord, bool]:
        now = utc_now()
        with self._connect() as conn:
            existing = conn.execute(
                self._sql("SELECT * FROM users WHERE user_id = ?"), (user_id,)
            ).fetchone()
            if existing is None:
                conn.execute(
                    self._sql(
                        """
                        INSERT INTO users (
                            user_id, username, first_name, last_name, role,
                            is_active, registered_at, last_seen_at, interaction_count
                        ) VALUES (?, ?, ?, ?, ?, 1, ?, ?, 1)
                        """
                    ),
                    (user_id, username, first_name, last_name, default_role, now, now),
                )
                is_new = True
            else:
                role = "superadmin" if default_role == "superadmin" else existing["role"]
                conn.execute(
                    self._sql(
                        """
                        UPDATE users
                        SET username = ?, first_name = ?, last_name = ?,
                            role = ?, is_active = 1, last_seen_at = ?,
                            interaction_count = interaction_count + 1
                        WHERE user_id = ?
                        """
                    ),
                    (username, first_name, last_name, role, now, user_id),
                )
                is_new = False

            row = conn.execute(
                self._sql("SELECT * FROM users WHERE user_id = ?"), (user_id,)
            ).fetchone()
        return self._to_user(row), is_new

    def get_user(self, user_id: int) -> Optional[UserRecord]:
        with self._connect() as conn:
            row = conn.execute(
                self._sql("SELECT * FROM users WHERE user_id = ?"), (user_id,)
            ).fetchone()
        return self._to_user(row) if row else None

    def set_user_role(self, user_id: int, role: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                self._sql("UPDATE users SET role = ? WHERE user_id = ?"),
                (role, user_id),
            )
            return cur.rowcount > 0

    def set_user_active(self, user_id: int, is_active: bool) -> None:
        with self._connect() as conn:
            conn.execute(
                self._sql("UPDATE users SET is_active = ? WHERE user_id = ?"),
                (1 if is_active else 0, user_id),
            )

    def list_staff(self) -> list[UserRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM users WHERE role != 'user' ORDER BY role, registered_at"
            ).fetchall()
        return [self._to_user(r) for r in rows]

    def get_target_user_ids(self, audience: str) -> list[int]:
        with self._connect() as conn:
            if audience == "admins":
                rows = conn.execute(
                    "SELECT user_id FROM users WHERE is_active = 1 AND role != 'user' ORDER BY user_id"
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT user_id FROM users WHERE is_active = 1 ORDER BY user_id"
                ).fetchall()
        return [int(r["user_id"]) for r in rows]

    def create_broadcast_job(
        self,
        created_by: int,
        media_type: str,
        file_id: Optional[str],
        text_content: str,
        audience: str,
        status: str,
        scheduled_at: Optional[str] = None,
    ) -> BroadcastJob:
        now = utc_now()
        with self._connect() as conn:
            if self.backend_name == "sqlite":
                cur = conn.execute(
                    """
                    INSERT INTO broadcast_jobs (
                        created_by, media_type, file_id, text_content,
                        audience, status, scheduled_at, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        created_by,
                        media_type,
                        file_id,
                        text_content,
                        audience,
                        status,
                        scheduled_at,
                        now,
                    ),
                )
                job_id = cur.lastrowid
            else:
                row = conn.execute(
                    """
                    INSERT INTO broadcast_jobs (
                        created_by, media_type, file_id, text_content,
                        audience, status, scheduled_at, created_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING id
                    """,
                    (
                        created_by,
                        media_type,
                        file_id,
                        text_content,
                        audience,
                        status,
                        scheduled_at,
                        now,
                    ),
                ).fetchone()
                job_id = row["id"]

            job_row = conn.execute(
                self._sql("SELECT * FROM broadcast_jobs WHERE id = ?"), (job_id,)
            ).fetchone()
        return self._to_job(job_row)

    def get_job(self, job_id: int) -> Optional[BroadcastJob]:
        with self._connect() as conn:
            row = conn.execute(
                self._sql("SELECT * FROM broadcast_jobs WHERE id = ?"), (job_id,)
            ).fetchone()
        return self._to_job(row) if row else None

    def list_recent_jobs(self, limit: int = 10) -> list[BroadcastJob]:
        with self._connect() as conn:
            rows = conn.execute(
                self._sql("SELECT * FROM broadcast_jobs ORDER BY id DESC LIMIT ?"),
                (limit,),
            ).fetchall()
        return [self._to_job(r) for r in rows]

    def fetch_due_scheduled_jobs(self, current_utc: str) -> list[BroadcastJob]:
        with self._connect() as conn:
            rows = conn.execute(
                self._sql(
                    """
                    SELECT * FROM broadcast_jobs
                    WHERE status = 'scheduled' AND scheduled_at <= ?
                    ORDER BY scheduled_at ASC
                    """
                ),
                (current_utc,),
            ).fetchall()
        return [self._to_job(r) for r in rows]

    def fetch_queued_jobs(self) -> list[BroadcastJob]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM broadcast_jobs WHERE status = 'queued' ORDER BY id ASC"
            ).fetchall()
        return [self._to_job(r) for r in rows]

    def mark_job_status(
        self,
        job_id: int,
        status: str,
        total_targets: Optional[int] = None,
        started_at: Optional[str] = None,
        finished_at: Optional[str] = None,
    ) -> bool:
        fields = ["status = ?"]
        params: list[Any] = [status]
        if total_targets is not None:
            fields.append("total_targets = ?")
            params.append(total_targets)
        if started_at is not None:
            fields.append("started_at = ?")
            params.append(started_at)
        if finished_at is not None:
            fields.append("finished_at = ?")
            params.append(finished_at)
        params.append(job_id)

        with self._connect() as conn:
            cur = conn.execute(
                self._sql(f"UPDATE broadcast_jobs SET {', '.join(fields)} WHERE id = ?"),
                tuple(params),
            )
            return cur.rowcount > 0

    def cancel_scheduled_job(self, job_id: int) -> bool:
        with self._connect() as conn:
            cur = conn.execute(
                self._sql(
                    "UPDATE broadcast_jobs SET status = 'cancelled' WHERE id = ? AND status = 'scheduled'"
                ),
                (job_id,),
            )
            return cur.rowcount > 0

    def update_job_counters(
        self,
        job_id: int,
        sent_delta: int = 0,
        failed_delta: int = 0,
        blocked_delta: int = 0,
        retried_delta: int = 0,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                self._sql(
                    """
                    UPDATE broadcast_jobs
                    SET sent_count = sent_count + ?,
                        failed_count = failed_count + ?,
                        blocked_count = blocked_count + ?,
                        retried_count = retried_count + ?
                    WHERE id = ?
                    """
                ),
                (sent_delta, failed_delta, blocked_delta, retried_delta, job_id),
            )

    def record_delivery(
        self,
        job_id: int,
        user_id: int,
        status: str,
        attempts: int,
        error_detail: Optional[str] = None,
    ) -> None:
        now = utc_now()
        with self._connect() as conn:
            conn.execute(
                self._sql(
                    """
                    INSERT INTO broadcast_delivery_logs (
                        job_id, user_id, status, attempts, error_detail, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """
                ),
                (
                    job_id,
                    user_id,
                    status,
                    attempts,
                    error_detail[:300] if error_detail else None,
                    now,
                ),
            )

    def record_audit(
        self, user_id: Optional[int], event: str, detail: str = ""
    ) -> None:
        now = utc_now()
        with self._connect() as conn:
            conn.execute(
                self._sql(
                    "INSERT INTO audit_logs (user_id, event, detail, created_at) VALUES (?, ?, ?, ?)"
                ),
                (user_id, event, detail[:500], now),
            )

    def record_backup(
        self, file_name: str, size_bytes: int, sha256: str, backend: str
    ) -> None:
        now = utc_now()
        with self._connect() as conn:
            conn.execute(
                self._sql(
                    """
                    INSERT INTO backup_logs (file_name, size_bytes, sha256, backend, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    """
                ),
                (file_name, size_bytes, sha256, backend, now),
            )

    def get_dashboard_metrics(self) -> dict[str, Any]:
        with self._connect() as conn:
            total_users = conn.execute("SELECT COUNT(*) AS c FROM users").fetchone()["c"]
            active_users = conn.execute(
                "SELECT COUNT(*) AS c FROM users WHERE is_active = 1"
            ).fetchone()["c"]
            staff_count = conn.execute(
                "SELECT COUNT(*) AS c FROM users WHERE role != 'user'"
            ).fetchone()["c"]
            total_jobs = conn.execute(
                "SELECT COUNT(*) AS c FROM broadcast_jobs"
            ).fetchone()["c"]
            scheduled_jobs = conn.execute(
                "SELECT COUNT(*) AS c FROM broadcast_jobs WHERE status = 'scheduled'"
            ).fetchone()["c"]
            running_jobs = conn.execute(
                "SELECT COUNT(*) AS c FROM broadcast_jobs WHERE status IN ('queued', 'running')"
            ).fetchone()["c"]
            agg = conn.execute(
                """
                SELECT
                    COALESCE(SUM(sent_count), 0) AS sent,
                    COALESCE(SUM(failed_count), 0) AS failed,
                    COALESCE(SUM(blocked_count), 0) AS blocked,
                    COALESCE(SUM(retried_count), 0) AS retried
                FROM broadcast_jobs
                """
            ).fetchone()
            error_events = conn.execute(
                "SELECT COUNT(*) AS c FROM audit_logs WHERE event LIKE '%error%' OR event = 'permission_denied'"
            ).fetchone()["c"]
            last_backup = conn.execute(
                "SELECT file_name, created_at FROM backup_logs ORDER BY id DESC LIMIT 1"
            ).fetchone()

        db_size_kb = 0.0
        if self.backend_name == "sqlite" and self.sqlite_path and self.sqlite_path.exists():
            db_size_kb = round(self.sqlite_path.stat().st_size / 1024, 1)

        sent = int(agg["sent"])
        failed = int(agg["failed"])
        attempted = sent + failed
        success_rate = round((sent / attempted) * 100, 1) if attempted > 0 else 0.0

        return {
            "backend": self.backend_name,
            "db_size_kb": db_size_kb,
            "total_users": int(total_users),
            "active_users": int(active_users),
            "inactive_users": int(total_users) - int(active_users),
            "staff_count": int(staff_count),
            "total_jobs": int(total_jobs),
            "scheduled_jobs": int(scheduled_jobs),
            "running_jobs": int(running_jobs),
            "total_sent": sent,
            "total_failed": failed,
            "total_blocked": int(agg["blocked"]),
            "total_retried": int(agg["retried"]),
            "success_rate": success_rate,
            "error_events": int(error_events),
            "last_backup": (
                f"{last_backup['file_name']} ({last_backup['created_at']} UTC)"
                if last_backup
                else "Belum ada"
            ),
        }

    @staticmethod
    def _to_user(row: Any) -> UserRecord:
        return UserRecord(
            user_id=int(row["user_id"]),
            username=row["username"],
            first_name=row["first_name"],
            last_name=row["last_name"],
            role=row["role"],
            is_active=bool(row["is_active"]),
            registered_at=row["registered_at"],
            last_seen_at=row["last_seen_at"],
            interaction_count=int(row["interaction_count"]),
        )

    @staticmethod
    def _to_job(row: Any) -> BroadcastJob:
        return BroadcastJob(
            id=int(row["id"]),
            created_by=int(row["created_by"]),
            media_type=row["media_type"],
            file_id=row["file_id"],
            text_content=row["text_content"],
            audience=row["audience"],
            status=row["status"],
            scheduled_at=row["scheduled_at"],
            created_at=row["created_at"],
            started_at=row["started_at"],
            finished_at=row["finished_at"],
            total_targets=int(row["total_targets"]),
            sent_count=int(row["sent_count"]),
            failed_count=int(row["failed_count"]),
            blocked_count=int(row["blocked_count"]),
            retried_count=int(row["retried_count"]),
        )


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
