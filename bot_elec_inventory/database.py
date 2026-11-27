"""SQLite database for electronic SKU catalog, serial number tracking, warranty, and service logs."""

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator, Optional

DEFAULT_DEVICES = [
    ("ELC-LPT-01", "Laptop ThinkPad L14 Gen 4", "Lenovo", "Laptop", 12500000, 4, 2, "Rak A1", 12),
    ("ELC-MON-02", "Monitor IPS 24 Inch FHD", "Dell", "Monitor", 2400000, 2, 3, "Rak A2", 24),
    ("ELC-RTR-03", "Router Dual Band Gigabit", "MikroTik", "Jaringan", 950000, 6, 2, "Rak B1", 12),
    ("ELC-UPS-04", "UPS 1200VA Sinewave", "APC", "Daya", 1850000, 1, 2, "Rak C1", 24),
]

DEFAULT_SERIALS = [
    ("SN-LNV-2026-001", "ELC-LPT-01", "Tersedia", "Gudang", "2027-11-27"),
    ("SN-LNV-2026-002", "ELC-LPT-01", "Servis", "Teknisi Andi", "2027-11-27"),
    ("SN-DEL-2026-010", "ELC-MON-02", "Tersedia", "Gudang", "2028-11-27"),
    ("SN-MTK-2026-021", "ELC-RTR-03", "Tersedia", "Gudang", "2027-11-27"),
]


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


@dataclass(frozen=True)
class DeviceSKU:
    sku: str
    name: str
    brand: str
    category: str
    unit_price: int
    stock: int
    min_stock: int
    location: str
    warranty_months: int


@dataclass(frozen=True)
class SerialUnit:
    serial_no: str
    sku: str
    status: str
    holder: str
    warranty_until: str
    updated_at: str


class ElecDatabase:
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
                CREATE TABLE IF NOT EXISTS devices (
                    sku TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    brand TEXT NOT NULL,
                    category TEXT NOT NULL,
                    unit_price INTEGER NOT NULL,
                    stock INTEGER NOT NULL DEFAULT 0,
                    min_stock INTEGER NOT NULL DEFAULT 1,
                    location TEXT NOT NULL,
                    warranty_months INTEGER NOT NULL DEFAULT 12
                );

                CREATE TABLE IF NOT EXISTS serial_units (
                    serial_no TEXT PRIMARY KEY,
                    sku TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'Tersedia',
                    holder TEXT NOT NULL DEFAULT 'Gudang',
                    warranty_until TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS stock_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sku TEXT NOT NULL,
                    serial_no TEXT,
                    action TEXT NOT NULL,
                    delta INTEGER NOT NULL,
                    actor_id INTEGER NOT NULL,
                    note TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            if conn.execute("SELECT COUNT(*) FROM devices").fetchone()[0] == 0:
                conn.executemany(
                    "INSERT INTO devices VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    DEFAULT_DEVICES,
                )
            if conn.execute("SELECT COUNT(*) FROM serial_units").fetchone()[0] == 0:
                now = utc_now()
                conn.executemany(
                    "INSERT INTO serial_units VALUES (?, ?, ?, ?, ?, ?)",
                    [(s, k, st, h, w, now) for s, k, st, h, w in DEFAULT_SERIALS],
                )

    def list_devices(self, low_only: bool = False) -> list[DeviceSKU]:
        sql = (
            "SELECT * FROM devices WHERE stock <= min_stock ORDER BY stock ASC"
            if low_only
            else "SELECT * FROM devices ORDER BY category, name"
        )
        with self._connect() as conn:
            rows = conn.execute(sql).fetchall()
        return [self._to_dev(r) for r in rows]

    def get_device(self, sku: str) -> Optional[DeviceSKU]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM devices WHERE upper(sku) = upper(?)", (sku.strip(),)
            ).fetchone()
        return self._to_dev(row) if row else None

    def get_serial(self, serial_no: str) -> Optional[SerialUnit]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM serial_units WHERE upper(serial_no) = upper(?)",
                (serial_no.strip(),),
            ).fetchone()
        return self._to_serial(row) if row else None

    def list_serials_by_status(self, status: str) -> list[SerialUnit]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM serial_units WHERE lower(status) = lower(?) ORDER BY updated_at DESC",
                (status,),
            ).fetchall()
        return [self._to_serial(r) for r in rows]

    def add_unit(self, sku: str, serial_no: str, actor_id: int, note: str = "Unit masuk") -> tuple[DeviceSKU, SerialUnit]:
        dev = self.get_device(sku)
        if not dev:
            raise LookupError(f"SKU '{sku}' tidak ditemukan.")
        now = utc_now()
        warranty_until = (
            datetime.now(timezone.utc) + timedelta(days=30 * dev.warranty_months)
        ).strftime("%Y-%m-%d")
        with self._connect() as conn:
            if conn.execute(
                "SELECT 1 FROM serial_units WHERE upper(serial_no) = upper(?)",
                (serial_no.strip(),),
            ).fetchone():
                raise ValueError(f"Nomor seri '{serial_no}' sudah terdaftar.")
            conn.execute(
                "INSERT INTO serial_units VALUES (?, ?, 'Tersedia', 'Gudang', ?, ?)",
                (serial_no.strip().upper(), dev.sku, warranty_until, now),
            )
            conn.execute(
                "UPDATE devices SET stock = stock + 1 WHERE sku = ?", (dev.sku,)
            )
            conn.execute(
                "INSERT INTO stock_logs (sku, serial_no, action, delta, actor_id, note, created_at) VALUES (?, ?, 'MASUK', 1, ?, ?, ?)",
                (dev.sku, serial_no.strip().upper(), actor_id, note, now),
            )
        return self.get_device(dev.sku), self.get_serial(serial_no)

    def update_unit_status(
        self, serial_no: str, new_status: str, holder: str, actor_id: int
    ) -> tuple[DeviceSKU, SerialUnit]:
        unit = self.get_serial(serial_no)
        if not unit:
            raise LookupError(f"Nomor seri '{serial_no}' tidak ditemukan.")
        delta = 0
        if unit.status == "Tersedia" and new_status in ("Terjual", "Dipinjam", "Servis"):
            delta = -1
        elif unit.status in ("Dipinjam", "Servis") and new_status == "Tersedia":
            delta = 1
        now = utc_now()
        with self._connect() as conn:
            if delta < 0:
                cur_stock = int(
                    conn.execute("SELECT stock FROM devices WHERE sku = ?", (unit.sku,)).fetchone()["stock"]
                )
                if cur_stock <= 0:
                    raise ValueError(f"Stok SKU {unit.sku} sudah 0.")
            conn.execute(
                "UPDATE serial_units SET status = ?, holder = ?, updated_at = ? WHERE serial_no = ?",
                (new_status, holder, now, unit.serial_no),
            )
            if delta != 0:
                conn.execute(
                    "UPDATE devices SET stock = stock + ? WHERE sku = ?",
                    (delta, unit.sku),
                )
            conn.execute(
                "INSERT INTO stock_logs (sku, serial_no, action, delta, actor_id, note, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (unit.sku, unit.serial_no, new_status.upper(), delta, actor_id, f"Holder: {holder}", now),
            )
        return self.get_device(unit.sku), self.get_serial(unit.serial_no)

    @staticmethod
    def _to_dev(row: sqlite3.Row) -> DeviceSKU:
        return DeviceSKU(
            row["sku"],
            row["name"],
            row["brand"],
            row["category"],
            int(row["unit_price"]),
            int(row["stock"]),
            int(row["min_stock"]),
            row["location"],
            int(row["warranty_months"]),
        )

    @staticmethod
    def _to_serial(row: sqlite3.Row) -> SerialUnit:
        return SerialUnit(
            row["serial_no"],
            row["sku"],
            row["status"],
            row["holder"],
            row["warranty_until"],
            row["updated_at"],
        )


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
