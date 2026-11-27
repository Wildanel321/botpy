"""SQLite persistence layer for UMKM products, sales transactions, and profit recapitulation."""

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Iterator, Optional

DEFAULT_PRODUCTS = [
    ("KRI-01", "Keripik Singkong Balado 200g", "Snack", 9000, 15000, 50),
    ("KOP-02", "Kopi Robusta Bubuk 250g", "Minuman", 22000, 35000, 30),
    ("SBL-03", "Sambal Bawang Botol 150ml", "Kuliner", 12000, 22000, 40),
    ("BTK-04", "Totebag Batik Ecoprint", "Kerajinan", 35000, 65000, 15),
]


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


@dataclass(frozen=True)
class Product:
    sku: str
    name: str
    category: str
    cost_price: int
    sell_price: int
    stock: int


@dataclass(frozen=True)
class SaleRecord:
    id: int
    trx_code: str
    sku: str
    product_name: str
    qty: int
    unit_price: int
    revenue: int
    profit: int
    payment_method: str
    cashier_id: int
    is_voided: bool
    created_at: str


class SalesDatabase:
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
                CREATE TABLE IF NOT EXISTS products (
                    sku TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    cost_price INTEGER NOT NULL,
                    sell_price INTEGER NOT NULL,
                    stock INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS sales (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    trx_code TEXT UNIQUE NOT NULL,
                    sku TEXT NOT NULL,
                    product_name TEXT NOT NULL,
                    qty INTEGER NOT NULL,
                    unit_price INTEGER NOT NULL,
                    revenue INTEGER NOT NULL,
                    profit INTEGER NOT NULL,
                    payment_method TEXT NOT NULL,
                    cashier_id INTEGER NOT NULL,
                    is_voided INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );
                """
            )
            if conn.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
                conn.executemany(
                    "INSERT INTO products (sku, name, category, cost_price, sell_price, stock) VALUES (?, ?, ?, ?, ?, ?)",
                    DEFAULT_PRODUCTS,
                )

    def list_products(self) -> list[Product]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM products ORDER BY category, name").fetchall()
        return [
            Product(r["sku"], r["name"], r["category"], int(r["cost_price"]), int(r["sell_price"]), int(r["stock"]))
            for r in rows
        ]

    def get_product(self, sku: str) -> Optional[Product]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM products WHERE upper(sku) = upper(?)", (sku.strip(),)
            ).fetchone()
        if not row:
            return None
        return Product(row["sku"], row["name"], row["category"], int(row["cost_price"]), int(row["sell_price"]), int(row["stock"]))

    def upsert_product(
        self, sku: str, name: str, category: str, cost_price: int, sell_price: int, stock: int
    ) -> Product:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO products (sku, name, category, cost_price, sell_price, stock)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(sku) DO UPDATE SET
                    name = excluded.name,
                    category = excluded.category,
                    cost_price = excluded.cost_price,
                    sell_price = excluded.sell_price,
                    stock = excluded.stock
                """,
                (sku.upper(), name, category, cost_price, sell_price, stock),
            )
        return self.get_product(sku)

    def record_sale(
        self, sku: str, qty: int, payment_method: str, cashier_id: int
    ) -> SaleRecord:
        if qty <= 0:
            raise ValueError("Jumlah terjual harus lebih dari 0.")
        now = utc_now()
        date_tag = datetime.now(timezone.utc).strftime("%Y%m%d")
        with self._connect() as conn:
            p = conn.execute(
                "SELECT * FROM products WHERE upper(sku) = upper(?)", (sku.strip(),)
            ).fetchone()
            if not p:
                raise LookupError(f"Produk SKU '{sku}' tidak ditemukan.")
            if int(p["stock"]) < qty:
                raise ValueError(f"Stok '{p['name']}' kurang (tersedia {p['stock']}).")

            revenue = int(p["sell_price"]) * qty
            profit = (int(p["sell_price"]) - int(p["cost_price"])) * qty
            conn.execute(
                "UPDATE products SET stock = stock - ? WHERE sku = ?", (qty, p["sku"])
            )
            cur = conn.execute(
                """
                INSERT INTO sales (
                    trx_code, sku, product_name, qty, unit_price, revenue, profit,
                    payment_method, cashier_id, is_voided, created_at
                ) VALUES ('PENDING', ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                """,
                (p["sku"], p["name"], qty, int(p["sell_price"]), revenue, profit, payment_method, cashier_id, now),
            )
            sid = cur.lastrowid
            tcode = f"TRX-{date_tag}-{sid:04d}"
            conn.execute("UPDATE sales SET trx_code = ? WHERE id = ?", (tcode, sid))
            row = conn.execute("SELECT * FROM sales WHERE id = ?", (sid,)).fetchone()
        return self._to_sale(row)

    def void_sale(self, trx_code: str) -> Optional[SaleRecord]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM sales WHERE upper(trx_code) = upper(?)", (trx_code.strip(),)
            ).fetchone()
            if not row or row["is_voided"]:
                return None
            conn.execute("UPDATE sales SET is_voided = 1 WHERE id = ?", (row["id"],))
            conn.execute(
                "UPDATE products SET stock = stock + ? WHERE sku = ?",
                (int(row["qty"]), row["sku"]),
            )
            updated = conn.execute("SELECT * FROM sales WHERE id = ?", (row["id"],)).fetchone()
        return self._to_sale(updated)

    def list_recent_sales(self, limit: int = 8) -> list[SaleRecord]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM sales ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._to_sale(r) for r in rows]

    def get_recap(self, days: int = 1) -> dict[str, object]:
        cutoff = (
            datetime.now(timezone.utc) - timedelta(days=days - 1)
        ).strftime("%Y-%m-%d 00:00:00")
        with self._connect() as conn:
            agg = conn.execute(
                """
                SELECT COUNT(*) AS trx_count,
                       COALESCE(SUM(qty), 0) AS unit_sold,
                       COALESCE(SUM(revenue), 0) AS revenue,
                       COALESCE(SUM(profit), 0) AS profit
                FROM sales
                WHERE is_voided = 0 AND created_at >= ?
                """,
                (cutoff,),
            ).fetchone()
            by_pay = conn.execute(
                """
                SELECT payment_method, COALESCE(SUM(revenue), 0) AS rev
                FROM sales
                WHERE is_voided = 0 AND created_at >= ?
                GROUP BY payment_method
                """,
                (cutoff,),
            ).fetchall()
            top_products = conn.execute(
                """
                SELECT product_name, SUM(qty) AS qty_sum, SUM(revenue) AS rev_sum
                FROM sales
                WHERE is_voided = 0 AND created_at >= ?
                GROUP BY product_name ORDER BY qty_sum DESC LIMIT 3
                """,
                (cutoff,),
            ).fetchall()
        return {
            "trx_count": int(agg["trx_count"]),
            "unit_sold": int(agg["unit_sold"]),
            "revenue": int(agg["revenue"]),
            "profit": int(agg["profit"]),
            "by_payment": [dict(r) for r in by_pay],
            "top_products": [dict(r) for r in top_products],
        }

    @staticmethod
    def _to_sale(row: sqlite3.Row) -> SaleRecord:
        return SaleRecord(
            id=int(row["id"]),
            trx_code=row["trx_code"],
            sku=row["sku"],
            product_name=row["product_name"],
            qty=int(row["qty"]),
            unit_price=int(row["unit_price"]),
            revenue=int(row["revenue"]),
            profit=int(row["profit"]),
            payment_method=row["payment_method"],
            cashier_id=int(row["cashier_id"]),
            is_voided=bool(row["is_voided"]),
            created_at=row["created_at"],
        )


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
