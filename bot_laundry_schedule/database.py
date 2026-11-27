"""SQLite database for kiloan laundry customer registration and time-slot scheduling."""

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional

PACKAGES = {
    "REG": ("Reguler Kiloan (2 Hari)", 7000),
    "KILAT": ("Kilat Kiloan (1 Hari)", 10000),
    "EXP": ("Express 6 Jam", 14000),
    "SETRIKA": ("Setrika Kiloan Saja", 4500),
}

SLOTS = [
    ("PAGI", "08:00 - 11:00"),
    ("SIANG", "12:00 - 15:00"),
    ("SORE", "16:00 - 19:00"),
]


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


@dataclass(frozen=True)
class Customer:
    user_id: int
    full_name: str
    phone: str
    address: str
    registered_at: str


@dataclass(frozen=True)
class KiloBooking:
    id: int
    booking_code: str
    user_id: int
    customer_name: str
    phone: str
    address: str
    package_code: str
    package_name: str
    price_per_kg: int
    weight_kg: float
    total_price: int
    schedule_date: str
    slot_code: str
    slot_label: str
    status: str
    created_at: str


class ScheduleDatabase:
    def __init__(self, db_path: Path, slot_capacity_kg: float = 50.0) -> None:
        self.db_path = db_path
        self.slot_capacity_kg = slot_capacity_kg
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
                CREATE TABLE IF NOT EXISTS customers (
                    user_id INTEGER PRIMARY KEY,
                    full_name TEXT NOT NULL,
                    phone TEXT NOT NULL,
                    address TEXT NOT NULL,
                    registered_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS kilo_bookings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    booking_code TEXT UNIQUE NOT NULL,
                    user_id INTEGER NOT NULL,
                    customer_name TEXT NOT NULL,
                    phone TEXT NOT NULL,
                    address TEXT NOT NULL,
                    package_code TEXT NOT NULL,
                    package_name TEXT NOT NULL,
                    price_per_kg INTEGER NOT NULL,
                    weight_kg REAL NOT NULL,
                    total_price INTEGER NOT NULL,
                    schedule_date TEXT NOT NULL,
                    slot_code TEXT NOT NULL,
                    slot_label TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'Terjadwal',
                    created_at TEXT NOT NULL
                );
                """
            )

    def upsert_customer(
        self, user_id: int, full_name: str, phone: str, address: str
    ) -> Customer:
        now = utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO customers (user_id, full_name, phone, address, registered_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    full_name = excluded.full_name,
                    phone = excluded.phone,
                    address = excluded.address
                """,
                (user_id, full_name, phone, address, now),
            )
            row = conn.execute(
                "SELECT * FROM customers WHERE user_id = ?", (user_id,)
            ).fetchone()
        return Customer(
            user_id=int(row["user_id"]),
            full_name=row["full_name"],
            phone=row["phone"],
            address=row["address"],
            registered_at=row["registered_at"],
        )

    def get_customer(self, user_id: int) -> Optional[Customer]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM customers WHERE user_id = ?", (user_id,)
            ).fetchone()
        if not row:
            return None
        return Customer(
            user_id=int(row["user_id"]),
            full_name=row["full_name"],
            phone=row["phone"],
            address=row["address"],
            registered_at=row["registered_at"],
        )

    def get_slot_used_kg(self, schedule_date: str, slot_code: str) -> float:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT COALESCE(SUM(weight_kg), 0) AS used
                FROM kilo_bookings
                WHERE schedule_date = ? AND slot_code = ? AND status != 'Dibatalkan'
                """,
                (schedule_date, slot_code),
            ).fetchone()
        return float(row["used"])

    def create_booking(
        self,
        customer: Customer,
        package_code: str,
        weight_kg: float,
        schedule_date: str,
        slot_code: str,
    ) -> KiloBooking:
        pkg_name, price = PACKAGES[package_code]
        slot_label = dict(SLOTS)[slot_code]
        used = self.get_slot_used_kg(schedule_date, slot_code)
        if used + weight_kg > self.slot_capacity_kg:
            sisa = max(0.0, self.slot_capacity_kg - used)
            raise ValueError(
                f"Kapasitas slot {slot_label} pada {schedule_date} penuh (sisa {sisa:g} kg)."
            )

        total_price = int(round(weight_kg * price))
        now = utc_now()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO kilo_bookings (
                    booking_code, user_id, customer_name, phone, address,
                    package_code, package_name, price_per_kg, weight_kg,
                    total_price, schedule_date, slot_code, slot_label, status, created_at
                ) VALUES ('PENDING', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Terjadwal', ?)
                """,
                (
                    customer.user_id,
                    customer.full_name,
                    customer.phone,
                    customer.address,
                    package_code,
                    pkg_name,
                    price,
                    weight_kg,
                    total_price,
                    schedule_date,
                    slot_code,
                    slot_label,
                    now,
                ),
            )
            bid = cur.lastrowid
            bcode = f"LKS-{schedule_date.replace('-', '')}-{bid:04d}"
            conn.execute(
                "UPDATE kilo_bookings SET booking_code = ? WHERE id = ?", (bcode, bid)
            )
            row = conn.execute(
                "SELECT * FROM kilo_bookings WHERE id = ?", (bid,)
            ).fetchone()
        return self._to_booking(row)

    def get_booking(self, booking_code: str) -> Optional[KiloBooking]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM kilo_bookings WHERE upper(booking_code) = upper(?)",
                (booking_code.strip(),),
            ).fetchone()
        return self._to_booking(row) if row else None

    def list_user_bookings(self, user_id: int, limit: int = 6) -> list[KiloBooking]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM kilo_bookings WHERE user_id = ? ORDER BY id DESC LIMIT ?",
                (user_id, limit),
            ).fetchall()
        return [self._to_booking(r) for r in rows]

    def list_bookings_by_date(self, schedule_date: str) -> list[KiloBooking]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM kilo_bookings WHERE schedule_date = ? ORDER BY slot_code, id ASC",
                (schedule_date,),
            ).fetchall()
        return [self._to_booking(r) for r in rows]

    def update_status(self, booking_code: str, status: str) -> Optional[KiloBooking]:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE kilo_bookings SET status = ? WHERE upper(booking_code) = upper(?)",
                (status, booking_code.strip()),
            )
            if cur.rowcount == 0:
                return None
            row = conn.execute(
                "SELECT * FROM kilo_bookings WHERE upper(booking_code) = upper(?)",
                (booking_code.strip(),),
            ).fetchone()
        return self._to_booking(row) if row else None

    @staticmethod
    def _to_booking(row: sqlite3.Row) -> KiloBooking:
        return KiloBooking(
            id=int(row["id"]),
            booking_code=row["booking_code"],
            user_id=int(row["user_id"]),
            customer_name=row["customer_name"],
            phone=row["phone"],
            address=row["address"],
            package_code=row["package_code"],
            package_name=row["package_name"],
            price_per_kg=int(row["price_per_kg"]),
            weight_kg=float(row["weight_kg"]),
            total_price=int(row["total_price"]),
            schedule_date=row["schedule_date"],
            slot_code=row["slot_code"],
            slot_label=row["slot_label"],
            status=row["status"],
            created_at=row["created_at"],
        )


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
