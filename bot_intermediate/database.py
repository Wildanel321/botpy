"""SQLite persistence layer for users, activity logs, and broadcast history."""

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional


def utc_now_iso() -> str:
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


class Database:
    """Thread-safe SQLite wrapper using WAL mode for concurrent reads/writes."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=15.0)
        conn.row_factory = sqlite3.Row
        # WAL mode avoids reader/writer lock contention during broadcasts.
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

    def init_schema(self) -> None:
        """Create required tables if they do not exist yet."""
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    first_name TEXT NOT NULL,
                    last_name TEXT,
                    role TEXT NOT NULL DEFAULT 'user',
                    is_active INTEGER NOT NULL DEFAULT 1,
                    registered_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL,
                    interaction_count INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS activity_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    action TEXT NOT NULL,
                    detail TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_activity_logs_user_id
                    ON activity_logs(user_id);

                CREATE TABLE IF NOT EXISTS broadcast_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    admin_id INTEGER NOT NULL,
                    message_preview TEXT NOT NULL,
                    total_targets INTEGER NOT NULL,
                    sent_count INTEGER NOT NULL,
                    failed_count INTEGER NOT NULL,
                    deactivated_count INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def upsert_user(
        self,
        user_id: int,
        username: Optional[str],
        first_name: str,
        last_name: Optional[str],
        role: str = "user",
    ) -> tuple[UserRecord, bool]:
        """Register a new user or update an existing one. Returns (record, is_new)."""
        now = utc_now_iso()
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()

            if existing is None:
                conn.execute(
                    """
                    INSERT INTO users (
                        user_id, username, first_name, last_name,
                        role, is_active, registered_at, last_seen_at, interaction_count
                    ) VALUES (?, ?, ?, ?, ?, 1, ?, ?, 1)
                    """,
                    (user_id, username, first_name, last_name, role, now, now),
                )
                is_new = True
            else:
                effective_role = "admin" if role == "admin" else existing["role"]
                conn.execute(
                    """
                    UPDATE users
                    SET username = ?,
                        first_name = ?,
                        last_name = ?,
                        role = ?,
                        is_active = 1,
                        last_seen_at = ?,
                        interaction_count = interaction_count + 1
                    WHERE user_id = ?
                    """,
                    (username, first_name, last_name, effective_role, now, user_id),
                )
                is_new = False

            row = conn.execute(
                "SELECT * FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()

        return self._row_to_user(row), is_new

    def get_user(self, user_id: int) -> Optional[UserRecord]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
        return self._row_to_user(row) if row else None

    def touch_user(self, user_id: int) -> None:
        now = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE users
                SET last_seen_at = ?, interaction_count = interaction_count + 1
                WHERE user_id = ?
                """,
                (now, user_id),
            )

    def set_user_active(self, user_id: int, is_active: bool) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE users SET is_active = ? WHERE user_id = ?",
                (1 if is_active else 0, user_id),
            )

    def get_active_user_ids(self) -> list[int]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT user_id FROM users WHERE is_active = 1 ORDER BY registered_at ASC"
            ).fetchall()
        return [int(r["user_id"]) for r in rows]

    def log_activity(
        self, user_id: Optional[int], action: str, detail: str = ""
    ) -> None:
        now = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO activity_logs (user_id, action, detail, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (user_id, action, detail[:500], now),
            )

    def save_broadcast_history(
        self,
        admin_id: int,
        message_preview: str,
        total_targets: int,
        sent_count: int,
        failed_count: int,
        deactivated_count: int,
    ) -> None:
        now = utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO broadcast_history (
                    admin_id, message_preview, total_targets,
                    sent_count, failed_count, deactivated_count, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    admin_id,
                    message_preview[:200],
                    total_targets,
                    sent_count,
                    failed_count,
                    deactivated_count,
                    now,
                ),
            )

    def get_stats(self) -> dict[str, int]:
        with self._connect() as conn:
            total_users = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            active_users = conn.execute(
                "SELECT COUNT(*) FROM users WHERE is_active = 1"
            ).fetchone()[0]
            inactive_users = total_users - active_users
            admin_count = conn.execute(
                "SELECT COUNT(*) FROM users WHERE role = 'admin'"
            ).fetchone()[0]
            new_today = conn.execute(
                "SELECT COUNT(*) FROM users WHERE date(registered_at) = date('now')"
            ).fetchone()[0]
            total_broadcasts = conn.execute(
                "SELECT COUNT(*) FROM broadcast_history"
            ).fetchone()[0]
            total_activities = conn.execute(
                "SELECT COUNT(*) FROM activity_logs"
            ).fetchone()[0]

        return {
            "total_users": int(total_users),
            "active_users": int(active_users),
            "inactive_users": int(inactive_users),
            "admin_count": int(admin_count),
            "new_today": int(new_today),
            "total_broadcasts": int(total_broadcasts),
            "total_activities": int(total_activities),
        }

    @staticmethod
    def _row_to_user(row: sqlite3.Row) -> UserRecord:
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


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
