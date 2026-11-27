"""SQLite persistence layer for laundry services, orders, and payment confirmations."""

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


DEFAULT_SERVICES = [
    ("CKR", "Cuci Komplit Reguler (2-3 Hari)", "kg", 7000, "Cuci + kering + setrika + parfum"),
    ("CKX", "Cuci Komplit Express (6-12 Jam)", "kg", 12000, "Prioritas selesai hari yang sama"),
    ("CKL", "Cuci Kering Lipat", "kg", 5000, "Cuci bersih + kering + lipat rapi"),
    ("STR", "Setrika & Pewangi Saja", "kg", 4500, "Pakaian sudah dicuci, setrika uap"),
    ("BDC", "Bed Cover / Selimut Tebal", "pcs", 25000, "Dicuci terpisah + pengering suhu aman"),
    ("SPT", "Cuci Sepatu / Tas Kanvas", "pasang", 30000, "Deep clean manual + anti bau"),
]


@dataclass(frozen=True)
class LaundryService:
    code: str
    name: str
    unit: str
    price_per_unit: int
    description: str


@dataclass(frozen=True)
class LaundryOrder:
    id: int
    order_code: str
    user_id: int
    username: Optional[str]
    customer_name: str
    service_code: str
    service_name: str
    unit: str
    quantity: float
    unit_price: int
    total_price: int
    delivery_mode: str
    address: str
    notes: str
    payment_status: str
    order_status: str
    created_at: str
    updated_at: str


class LaundryDatabase:
    """Thread-safe SQLite database for laundry catalog and order lifecycle."""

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
                CREATE TABLE IF NOT EXISTS services (
                    code TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    unit TEXT NOT NULL,
                    price_per_unit INTEGER NOT NULL,
                    description TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    order_code TEXT UNIQUE NOT NULL,
                    user_id INTEGER NOT NULL,
                    username TEXT,
                    customer_name TEXT NOT NULL,
                    service_code TEXT NOT NULL,
                    service_name TEXT NOT NULL,
                    unit TEXT NOT NULL,
                    quantity REAL NOT NULL,
                    unit_price INTEGER NOT NULL,
                    total_price INTEGER NOT NULL,
                    delivery_mode TEXT NOT NULL,
                    address TEXT NOT NULL DEFAULT '',
                    notes TEXT NOT NULL DEFAULT '',
                    payment_status TEXT NOT NULL DEFAULT 'Menunggu Pembayaran',
                    order_status TEXT NOT NULL DEFAULT 'Menunggu Konfirmasi',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )
            count = conn.execute("SELECT COUNT(*) FROM services").fetchone()[0]
            if count == 0:
                conn.executemany(
                    "INSERT INTO services (code, name, unit, price_per_unit, description) VALUES (?, ?, ?, ?, ?)",
                    DEFAULT_SERVICES,
                )

    def list_services(self) -> list[LaundryService]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM services ORDER BY price_per_unit ASC").fetchall()
        return [
            LaundryService(
                code=r["code"],
                name=r["name"],
                unit=r["unit"],
                price_per_unit=int(r["price_per_unit"]),
                description=r["description"],
            )
            for r in rows
        ]

    def get_service(self, code: str) -> Optional[LaundryService]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM services WHERE upper(code) = upper(?)", (code.strip(),)
            ).fetchone()
        if not row:
            return None
        return LaundryService(
            code=row["code"],
            name=row["name"],
            unit=row["unit"],
            price_per_unit=int(row["price_per_unit"]),
            description=row["description"],
        )

    def create_order(
        self,
        user_id: int,
        username: Optional[str],
        customer_name: str,
        service: LaundryService,
        quantity: float,
        delivery_mode: str,
        address: str,
        notes: str = "",
    ) -> LaundryOrder:
        now = utc_now()
        date_tag = datetime.now(timezone.utc).strftime("%Y%m%d")
        total_price = int(round(service.price_per_unit * quantity))

        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO orders (
                    order_code, user_id, username, customer_name,
                    service_code, service_name, unit, quantity,
                    unit_price, total_price, delivery_mode, address, notes,
                    payment_status, order_status, created_at, updated_at
                ) VALUES ('PENDING', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Menunggu Pembayaran', 'Menunggu Konfirmasi', ?, ?)
                """,
                (
                    user_id,
                    username,
                    customer_name,
                    service.code,
                    service.name,
                    service.unit,
                    quantity,
                    service.price_per_unit,
                    total_price,
                    delivery_mode,
                    address,
                    notes,
                    now,
                    now,
                ),
            )
            order_id = cur.lastrowid
            order_code = f"LDR-{date_tag}-{order_id:04d}"
            conn.execute(
                "UPDATE orders SET order_code = ? WHERE id = ?",
                (order_code, order_id),
            )
            row = conn.execute(
                "SELECT * FROM orders WHERE id = ?", (order_id,)
            ).fetchone()
        return self._to_order(row)

    def get_order_by_code(self, order_code: str) -> Optional[LaundryOrder]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM orders WHERE upper(order_code) = upper(?)",
                (order_code.strip(),),
            ).fetchone()
        return self._to_order(row) if row else None

    def list_user_orders(self, user_id: int, limit: int = 8) -> list[LaundryOrder]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM orders WHERE user_id = ? ORDER BY id DESC LIMIT ?",
                (user_id, limit),
            ).fetchall()
        return [self._to_order(r) for r in rows]

    def list_recent_orders(self, limit: int = 10) -> list[LaundryOrder]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM orders ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [self._to_order(r) for r in rows]

    def update_order_status(
        self,
        order_code: str,
        order_status: Optional[str] = None,
        payment_status: Optional[str] = None,
    ) -> Optional[LaundryOrder]:
        fields: list[str] = ["updated_at = ?"]
        params: list[object] = [utc_now()]
        if order_status is not None:
            fields.append("order_status = ?")
            params.append(order_status)
        if payment_status is not None:
            fields.append("payment_status = ?")
            params.append(payment_status)
        params.append(order_code.strip())

        with self._connect() as conn:
            cur = conn.execute(
                f"UPDATE orders SET {', '.join(fields)} WHERE upper(order_code) = upper(?)",
                tuple(params),
            )
            if cur.rowcount == 0:
                return None
            row = conn.execute(
                "SELECT * FROM orders WHERE upper(order_code) = upper(?)",
                (order_code.strip(),),
            ).fetchone()
        return self._to_order(row) if row else None

    @staticmethod
    def _to_order(row: sqlite3.Row) -> LaundryOrder:
        return LaundryOrder(
            id=int(row["id"]),
            order_code=row["order_code"],
            user_id=int(row["user_id"]),
            username=row["username"],
            customer_name=row["customer_name"],
            service_code=row["service_code"],
            service_name=row["service_name"],
            unit=row["unit"],
            quantity=float(row["quantity"]),
            unit_price=int(row["unit_price"]),
            total_price=int(row["total_price"]),
            delivery_mode=row["delivery_mode"],
            address=row["address"],
            notes=row["notes"],
            payment_status=row["payment_status"],
            order_status=row["order_status"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
