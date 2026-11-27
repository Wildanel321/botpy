"""SQLite persistence layer for farm plots, harvest yields, quality grades, and distribution."""

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional

DEFAULT_PLOTS = [
    ("BLK-A1", "Blok A1 - Sawah Utara", "Padi Inpari 32", 2.5),
    ("BLK-B1", "Blok B1 - Tegalan Timur", "Jagung Hibrida", 1.8),
    ("BLK-C1", "Blok C1 - Kebun Selatan", "Cabai Merah", 0.9),
    ("BLK-D1", "Blok D1 - Lahan Barat", "Kedelai Anjasmoro", 1.2),
]


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


@dataclass(frozen=True)
class FarmPlot:
    code: str
    name: str
    commodity: str
    area_ha: float


@dataclass(frozen=True)
class HarvestRecord:
    id: int
    harvest_code: str
    plot_code: str
    commodity: str
    gross_kg: float
    remaining_kg: float
    grade: str
    moisture_pct: float
    harvest_date: str
    recorder_id: int
    notes: str


class HarvestDatabase:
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

    def init_schema_and_seed(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS plots (
                    code TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    commodity TEXT NOT NULL,
                    area_ha REAL NOT NULL
                );

                CREATE TABLE IF NOT EXISTS harvest_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    harvest_code TEXT UNIQUE NOT NULL,
                    plot_code TEXT NOT NULL,
                    commodity TEXT NOT NULL,
                    gross_kg REAL NOT NULL,
                    remaining_kg REAL NOT NULL,
                    grade TEXT NOT NULL,
                    moisture_pct REAL NOT NULL,
                    harvest_date TEXT NOT NULL,
                    recorder_id INTEGER NOT NULL,
                    notes TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS distributions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    harvest_code TEXT NOT NULL,
                    buyer_name TEXT NOT NULL,
                    qty_kg REAL NOT NULL,
                    price_per_kg INTEGER NOT NULL,
                    total_value INTEGER NOT NULL,
                    actor_id INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            if conn.execute("SELECT COUNT(*) FROM plots").fetchone()[0] == 0:
                conn.executemany(
                    "INSERT INTO plots (code, name, commodity, area_ha) VALUES (?, ?, ?, ?)",
                    DEFAULT_PLOTS,
                )

    def list_plots(self) -> list[FarmPlot]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM plots ORDER BY code").fetchall()
        return [
            FarmPlot(r["code"], r["name"], r["commodity"], float(r["area_ha"]))
            for r in rows
        ]

    def get_plot(self, code: str) -> Optional[FarmPlot]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM plots WHERE upper(code) = upper(?)", (code.strip(),)
            ).fetchone()
        return FarmPlot(row["code"], row["name"], row["commodity"], float(row["area_ha"])) if row else None

    def record_harvest(
        self,
        plot_code: str,
        gross_kg: float,
        grade: str,
        moisture_pct: float,
        recorder_id: int,
        notes: str = "",
    ) -> HarvestRecord:
        plot = self.get_plot(plot_code)
        if not plot:
            raise LookupError(f"Blok lahan '{plot_code}' tidak ditemukan.")
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        tag = today.replace("-", "")
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO harvest_records (
                    harvest_code, plot_code, commodity, gross_kg, remaining_kg,
                    grade, moisture_pct, harvest_date, recorder_id, notes
                ) VALUES ('PENDING', ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (plot.code, plot.commodity, gross_kg, gross_kg, grade, moisture_pct, today, recorder_id, notes),
            )
            hid = cur.lastrowid
            hcode = f"PAN-{tag}-{hid:04d}"
            conn.execute(
                "UPDATE harvest_records SET harvest_code = ? WHERE id = ?", (hcode, hid)
            )
            row = conn.execute(
                "SELECT * FROM harvest_records WHERE id = ?", (hid,)
            ).fetchone()
        return self._to_record(row)

    def distribute_harvest(
        self, harvest_code: str, buyer_name: str, qty_kg: float, price_per_kg: int, actor_id: int
    ) -> tuple[HarvestRecord, int]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM harvest_records WHERE upper(harvest_code) = upper(?)",
                (harvest_code.strip(),),
            ).fetchone()
            if not row:
                raise LookupError(f"Kode panen '{harvest_code}' tidak ditemukan.")
            rem = float(row["remaining_kg"])
            if qty_kg <= 0 or qty_kg > rem:
                raise ValueError(f"Stok panen tidak mencukupi (tersedia {rem:g} kg).")
            new_rem = rem - qty_kg
            total_val = int(round(qty_kg * price_per_kg))
            conn.execute(
                "UPDATE harvest_records SET remaining_kg = ? WHERE id = ?",
                (new_rem, row["id"]),
            )
            conn.execute(
                """
                INSERT INTO distributions (harvest_code, buyer_name, qty_kg, price_per_kg, total_value, actor_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (row["harvest_code"], buyer_name, qty_kg, price_per_kg, total_val, actor_id, utc_now()),
            )
            updated = conn.execute(
                "SELECT * FROM harvest_records WHERE id = ?", (row["id"],)
            ).fetchone()
        return self._to_record(updated), total_val

    def list_recent_harvests(self, limit: int = 8) -> list[HarvestRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM harvest_records ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._to_record(r) for r in rows]

    def get_summary(self) -> dict[str, object]:
        with self._connect() as conn:
            by_comm = conn.execute(
                """
                SELECT commodity,
                       COALESCE(SUM(gross_kg), 0) AS total_kg,
                       COALESCE(SUM(remaining_kg), 0) AS stock_kg
                FROM harvest_records GROUP BY commodity ORDER BY total_kg DESC
                """
            ).fetchall()
            by_grade = conn.execute(
                "SELECT grade, COALESCE(SUM(gross_kg), 0) AS kg FROM harvest_records GROUP BY grade"
            ).fetchall()
            sales = conn.execute(
                "SELECT COALESCE(SUM(qty_kg), 0) AS sold_kg, COALESCE(SUM(total_value), 0) AS rev FROM distributions"
            ).fetchone()
        return {
            "by_commodity": [dict(r) for r in by_comm],
            "by_grade": {r["grade"]: float(r["kg"]) for r in by_grade},
            "sold_kg": float(sales["sold_kg"]),
            "revenue": int(sales["rev"]),
        }

    @staticmethod
    def _to_record(row: sqlite3.Row) -> HarvestRecord:
        return HarvestRecord(
            id=int(row["id"]),
            harvest_code=row["harvest_code"],
            plot_code=row["plot_code"],
            commodity=row["commodity"],
            gross_kg=float(row["gross_kg"]),
            remaining_kg=float(row["remaining_kg"]),
            grade=row["grade"],
            moisture_pct=float(row["moisture_pct"]),
            harvest_date=row["harvest_date"],
            recorder_id=int(row["recorder_id"]),
            notes=row["notes"],
        )


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
