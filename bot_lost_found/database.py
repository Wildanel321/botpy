"""SQLite database for lost/found reports, potential match lookup, and ownership claims."""

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional

CATEGORIES = ["Elektronik", "Dokumen", "Tas/Dompet", "Kunci", "Kendaraan", "Lainnya"]


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


@dataclass(frozen=True)
class LostFoundReport:
    id: int
    report_code: str
    report_type: str
    item_name: str
    category: str
    location: str
    description: str
    contact: str
    photo_file_id: Optional[str]
    reporter_id: int
    status: str
    created_at: str


class LostFoundDatabase:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS reports (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    report_code TEXT UNIQUE NOT NULL,
                    report_type TEXT NOT NULL,
                    item_name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    location TEXT NOT NULL,
                    description TEXT NOT NULL,
                    contact TEXT NOT NULL,
                    photo_file_id TEXT,
                    reporter_id INTEGER NOT NULL,
                    status TEXT NOT NULL DEFAULT 'Terbuka',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS claims (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    report_code TEXT NOT NULL,
                    claimant_id INTEGER NOT NULL,
                    proof_note TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'Menunggu Verifikasi',
                    created_at TEXT NOT NULL
                );
                """
            )

    def create_report(
        self,
        report_type: str,
        item_name: str,
        category: str,
        location: str,
        description: str,
        contact: str,
        reporter_id: int,
        photo_file_id: Optional[str] = None,
    ) -> LostFoundReport:
        now = utc_now()
        prefix = "HLG" if report_type == "HILANG" else "TMN"
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO reports (
                    report_code, report_type, item_name, category, location,
                    description, contact, photo_file_id, reporter_id, status, created_at
                ) VALUES ('PENDING', ?, ?, ?, ?, ?, ?, ?, ?, 'Terbuka', ?)
                """,
                (
                    report_type,
                    item_name,
                    category,
                    location,
                    description,
                    contact,
                    photo_file_id,
                    reporter_id,
                    now,
                ),
            )
            rid = cur.lastrowid
            rcode = f"{prefix}-{rid:04d}"
            conn.execute(
                "UPDATE reports SET report_code = ? WHERE id = ?", (rcode, rid)
            )
            row = conn.execute("SELECT * FROM reports WHERE id = ?", (rid,)).fetchone()
        return self._to_report(row)

    def find_opposite_matches(self, report: LostFoundReport) -> list[LostFoundReport]:
        """Find open reports of opposite type in the same category or sharing item keywords."""
        opposite = "TEMUAN" if report.report_type == "HILANG" else "HILANG"
        words = [w.lower() for w in report.item_name.split() if len(w) >= 3]
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM reports WHERE report_type = ? AND status = 'Terbuka' ORDER BY id DESC",
                (opposite,),
            ).fetchall()
        matches: list[LostFoundReport] = []
        for r in rows:
            rep = self._to_report(r)
            haystack = f"{rep.item_name} {rep.description} {rep.location}".lower()
            if rep.category == report.category and (
                not words or any(w in haystack for w in words)
            ):
                matches.append(rep)
        return matches[:5]

    def search_reports(
        self, query: str = "", report_type: Optional[str] = None, limit: int = 8
    ) -> list[LostFoundReport]:
        clauses = ["1=1"]
        params: list[object] = []
        if report_type:
            clauses.append("report_type = ?")
            params.append(report_type)
        if query.strip():
            q = f"%{query.strip().lower()}%"
            clauses.append(
                "(lower(item_name) LIKE ? OR lower(location) LIKE ? OR lower(category) LIKE ? OR lower(report_code) LIKE ?)"
            )
            params.extend([q, q, q, q])
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM reports WHERE {' AND '.join(clauses)} ORDER BY id DESC LIMIT ?",
                tuple(params),
            ).fetchall()
        return [self._to_report(r) for r in rows]

    def get_report(self, report_code: str) -> Optional[LostFoundReport]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM reports WHERE upper(report_code) = upper(?)",
                (report_code.strip(),),
            ).fetchone()
        return self._to_report(row) if row else None

    def update_status(self, report_code: str, status: str) -> Optional[LostFoundReport]:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE reports SET status = ? WHERE upper(report_code) = upper(?)",
                (status, report_code.strip()),
            )
            if cur.rowcount == 0:
                return None
            row = conn.execute(
                "SELECT * FROM reports WHERE upper(report_code) = upper(?)",
                (report_code.strip(),),
            ).fetchone()
        return self._to_report(row) if row else None

    def add_claim(self, report_code: str, claimant_id: int, proof_note: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO claims (report_code, claimant_id, proof_note, status, created_at) VALUES (?, ?, ?, 'Menunggu Verifikasi', ?)",
                (report_code.strip().upper(), claimant_id, proof_note[:400], utc_now()),
            )

    @staticmethod
    def _to_report(row: sqlite3.Row) -> LostFoundReport:
        return LostFoundReport(
            id=int(row["id"]),
            report_code=row["report_code"],
            report_type=row["report_type"],
            item_name=row["item_name"],
            category=row["category"],
            location=row["location"],
            description=row["description"],
            contact=row["contact"],
            photo_file_id=row["photo_file_id"],
            reporter_id=int(row["reporter_id"]),
            status=row["status"],
            created_at=row["created_at"],
        )


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
