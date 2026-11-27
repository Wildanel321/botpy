"""SQLite storage for live agricultural inventory, custom FAQs, and Q&A logs."""

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


@dataclass(frozen=True)
class InventoryItem:
    id: int
    code: str
    name: str
    category: str
    unit: str
    quantity: float
    min_stock: float
    location: str
    expiry_date: str
    notes: str
    updated_at: str


@dataclass(frozen=True)
class FaqEntry:
    id: str
    category: str
    question: str
    keywords: list[str]
    answer: str


class AgriDatabase:
    """Thread-safe SQLite store for inventory items, stock movements, and Q&A logs."""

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

    def init_schema_and_seed(self, kb_path: Path) -> None:
        """Create tables and load initial inventory from agri_kb.json on first run."""
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS inventory_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    code TEXT UNIQUE NOT NULL,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    unit TEXT NOT NULL,
                    quantity REAL NOT NULL DEFAULT 0,
                    min_stock REAL NOT NULL DEFAULT 0,
                    location TEXT NOT NULL DEFAULT '',
                    expiry_date TEXT NOT NULL DEFAULT '-',
                    notes TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS stock_movements (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    item_code TEXT NOT NULL,
                    delta REAL NOT NULL,
                    new_quantity REAL NOT NULL,
                    actor_id INTEGER NOT NULL,
                    reason TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS custom_faqs (
                    id TEXT PRIMARY KEY,
                    category TEXT NOT NULL,
                    question TEXT NOT NULL,
                    keywords_json TEXT NOT NULL,
                    answer TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS qa_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    question TEXT NOT NULL,
                    matched_source TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

            existing_count = conn.execute(
                "SELECT COUNT(*) FROM inventory_items"
            ).fetchone()[0]
            if existing_count == 0 and kb_path.exists():
                data = json.loads(kb_path.read_text(encoding="utf-8"))
                now = utc_now()
                for item in data.get("initial_inventory", []):
                    conn.execute(
                        """
                        INSERT INTO inventory_items (
                            code, name, category, unit, quantity,
                            min_stock, location, expiry_date, notes, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            item["code"],
                            item["name"],
                            item["category"],
                            item["unit"],
                            float(item["quantity"]),
                            float(item["min_stock"]),
                            item.get("location", ""),
                            item.get("expiry_date", "-"),
                            item.get("notes", ""),
                            now,
                        ),
                    )

    def list_items(self, category: Optional[str] = None) -> list[InventoryItem]:
        with self._connect() as conn:
            if category:
                rows = conn.execute(
                    "SELECT * FROM inventory_items WHERE lower(category) = lower(?) ORDER BY name",
                    (category,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM inventory_items ORDER BY category, name"
                ).fetchall()
        return [self._to_item(r) for r in rows]

    def get_low_stock_items(self) -> list[InventoryItem]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM inventory_items WHERE quantity <= min_stock ORDER BY quantity ASC"
            ).fetchall()
        return [self._to_item(r) for r in rows]

    def find_item_by_code_or_name(self, query: str) -> list[InventoryItem]:
        q = f"%{query.strip().lower()}%"
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM inventory_items
                WHERE lower(code) LIKE ? OR lower(name) LIKE ? OR lower(category) LIKE ?
                ORDER BY name
                """,
                (q, q, q),
            ).fetchall()
        return [self._to_item(r) for r in rows]

    def get_item_by_code(self, code: str) -> Optional[InventoryItem]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM inventory_items WHERE upper(code) = upper(?)",
                (code.strip(),),
            ).fetchone()
        return self._to_item(row) if row else None

    def get_inventory_summary(self) -> dict[str, object]:
        with self._connect() as conn:
            total_items = conn.execute("SELECT COUNT(*) FROM inventory_items").fetchone()[0]
            low_count = conn.execute(
                "SELECT COUNT(*) FROM inventory_items WHERE quantity <= min_stock"
            ).fetchone()[0]
            total_qa = conn.execute("SELECT COUNT(*) FROM qa_logs").fetchone()[0]
            cat_rows = conn.execute(
                "SELECT category, COUNT(*) AS cnt FROM inventory_items GROUP BY category"
            ).fetchall()
            recent_moves = conn.execute(
                "SELECT item_code, delta, new_quantity, reason, created_at FROM stock_movements ORDER BY id DESC LIMIT 5"
            ).fetchall()
        return {
            "total_items": int(total_items),
            "low_count": int(low_count),
            "total_qa": int(total_qa),
            "by_category": {r["category"]: int(r["cnt"]) for r in cat_rows},
            "recent_moves": [dict(r) for r in recent_moves],
        }

    def adjust_stock(
        self, code: str, delta: float, actor_id: int, reason: str
    ) -> InventoryItem:
        """Add or subtract stock quantity atomically, blocking negative balances."""
        now = utc_now()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM inventory_items WHERE upper(code) = upper(?)",
                (code.strip(),),
            ).fetchone()
            if row is None:
                raise LookupError(f"Kode barang '{code}' tidak ditemukan.")

            new_qty = float(row["quantity"]) + delta
            if new_qty < 0:
                raise ValueError(
                    f"Stok '{row['name']}' tidak mencukupi (tersedia {row['quantity']} {row['unit']})."
                )

            conn.execute(
                "UPDATE inventory_items SET quantity = ?, updated_at = ? WHERE id = ?",
                (new_qty, now, row["id"]),
            )
            conn.execute(
                """
                INSERT INTO stock_movements (item_code, delta, new_quantity, actor_id, reason, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (row["code"], delta, new_qty, actor_id, reason[:250], now),
            )
            updated = conn.execute(
                "SELECT * FROM inventory_items WHERE id = ?", (row["id"],)
            ).fetchone()
        return self._to_item(updated)

    def add_custom_faq(
        self, category: str, question: str, keywords: list[str], answer: str
    ) -> FaqEntry:
        faq_id = f"custom-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')}"
        now = utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO custom_faqs (id, category, question, keywords_json, answer, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (faq_id, category, question, json.dumps(keywords), answer, now),
            )
        return FaqEntry(
            id=faq_id,
            category=category,
            question=question,
            keywords=keywords,
            answer=answer,
        )

    def list_custom_faqs(self) -> list[FaqEntry]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM custom_faqs ORDER BY created_at ASC"
            ).fetchall()
        return [
            FaqEntry(
                id=r["id"],
                category=r["category"],
                question=r["question"],
                keywords=json.loads(r["keywords_json"]),
                answer=r["answer"],
            )
            for r in rows
        ]

    def log_qa(
        self, user_id: int, question: str, matched_source: str, confidence: float
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO qa_logs (user_id, question, matched_source, confidence, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (user_id, question[:500], matched_source, confidence, utc_now()),
            )

    @staticmethod
    def _to_item(row: sqlite3.Row) -> InventoryItem:
        return InventoryItem(
            id=int(row["id"]),
            code=row["code"],
            name=row["name"],
            category=row["category"],
            unit=row["unit"],
            quantity=float(row["quantity"]),
            min_stock=float(row["min_stock"]),
            location=row["location"],
            expiry_date=row["expiry_date"],
            notes=row["notes"],
            updated_at=row["updated_at"],
        )


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
