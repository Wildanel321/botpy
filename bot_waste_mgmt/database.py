"""SQLite database for waste categories, member savings, deposits, pickups, and eco stats."""

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional

DEFAULT_WASTE_TYPES = [
    ("PLS", "Plastik PET / Botol Bersih", 3500, 10, "Daur Ulang"),
    ("KRD", "Kardus & Kertas Kering", 2200, 6, "Daur Ulang"),
    ("LGM", "Kaleng & Logam Aluminium", 9500, 20, "Daur Ulang"),
    ("KAC", "Botol Kaca Utuh", 1200, 4, "Daur Ulang"),
    ("ORG", "Sampah Organik Terpilah (Kompos)", 500, 5, "Komposting"),
    ("EWS", "Sampah Elektronik (E-Waste)", 6000, 15, "Penanganan Khusus"),
]


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


@dataclass(frozen=True)
class WasteType:
    code: str
    name: str
    price_per_kg: int
    points_per_kg: int
    treatment: str


@dataclass(frozen=True)
class WasteMember:
    user_id: int
    full_name: str
    rt_address: str
    balance_rp: int
    points: int
    total_kg: float


@dataclass(frozen=True)
class WasteDeposit:
    id: int
    deposit_code: str
    user_id: int
    member_name: str
    waste_code: str
    waste_name: str
    weight_kg: float
    value_rp: int
    points_earned: int
    pickup_mode: str
    status: str
    created_at: str


class WasteDatabase:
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
                CREATE TABLE IF NOT EXISTS waste_types (
                    code TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    price_per_kg INTEGER NOT NULL,
                    points_per_kg INTEGER NOT NULL,
                    treatment TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS members (
                    user_id INTEGER PRIMARY KEY,
                    full_name TEXT NOT NULL,
                    rt_address TEXT NOT NULL,
                    balance_rp INTEGER NOT NULL DEFAULT 0,
                    points INTEGER NOT NULL DEFAULT 0,
                    total_kg REAL NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS deposits (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    deposit_code TEXT UNIQUE NOT NULL,
                    user_id INTEGER NOT NULL,
                    member_name TEXT NOT NULL,
                    waste_code TEXT NOT NULL,
                    waste_name TEXT NOT NULL,
                    weight_kg REAL NOT NULL,
                    value_rp INTEGER NOT NULL,
                    points_earned INTEGER NOT NULL,
                    pickup_mode TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'Menunggu Penimbangan',
                    created_at TEXT NOT NULL
                );
                """
            )
            if conn.execute("SELECT COUNT(*) FROM waste_types").fetchone()[0] == 0:
                conn.executemany(
                    "INSERT INTO waste_types VALUES (?, ?, ?, ?, ?)",
                    DEFAULT_WASTE_TYPES,
                )

    def list_waste_types(self) -> list[WasteType]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM waste_types ORDER BY price_per_kg DESC").fetchall()
        return [
            WasteType(r["code"], r["name"], int(r["price_per_kg"]), int(r["points_per_kg"]), r["treatment"])
            for r in rows
        ]

    def get_waste_type(self, code: str) -> Optional[WasteType]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM waste_types WHERE upper(code) = upper(?)", (code.strip(),)
            ).fetchone()
        return (
            WasteType(row["code"], row["name"], int(row["price_per_kg"]), int(row["points_per_kg"]), row["treatment"])
            if row
            else None
        )

    def upsert_member(self, user_id: int, full_name: str, rt_address: str) -> WasteMember:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO members (user_id, full_name, rt_address)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    full_name = excluded.full_name,
                    rt_address = excluded.rt_address
                """,
                (user_id, full_name, rt_address),
            )
            row = conn.execute("SELECT * FROM members WHERE user_id = ?", (user_id,)).fetchone()
        return WasteMember(int(row["user_id"]), row["full_name"], row["rt_address"], int(row["balance_rp"]), int(row["points"]), float(row["total_kg"]))

    def get_member(self, user_id: int) -> Optional[WasteMember]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM members WHERE user_id = ?", (user_id,)).fetchone()
        return (
            WasteMember(int(row["user_id"]), row["full_name"], row["rt_address"], int(row["balance_rp"]), int(row["points"]), float(row["total_kg"]))
            if row
            else None
        )

    def create_deposit(
        self, member: WasteMember, waste_code: str, weight_kg: float, pickup_mode: str
    ) -> WasteDeposit:
        wt = self.get_waste_type(waste_code)
        if not wt:
            raise LookupError("Jenis sampah tidak ditemukan.")
        val_rp = int(round(wt.price_per_kg * weight_kg))
        pts = int(round(wt.points_per_kg * weight_kg))
        now = utc_now()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO deposits (
                    deposit_code, user_id, member_name, waste_code, waste_name,
                    weight_kg, value_rp, points_earned, pickup_mode, status, created_at
                ) VALUES ('PENDING', ?, ?, ?, ?, ?, ?, ?, ?, 'Menunggu Penimbangan', ?)
                """,
                (member.user_id, member.full_name, wt.code, wt.name, weight_kg, val_rp, pts, pickup_mode, now),
            )
            did = cur.lastrowid
            dcode = f"SMP-{did:04d}"
            conn.execute("UPDATE deposits SET deposit_code = ? WHERE id = ?", (dcode, did))
            row = conn.execute("SELECT * FROM deposits WHERE id = ?", (did,)).fetchone()
        return self._to_dep(row)

    def confirm_deposit(self, deposit_code: str, actual_kg: Optional[float] = None) -> Optional[WasteDeposit]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM deposits WHERE upper(deposit_code) = upper(?)",
                (deposit_code.strip(),),
            ).fetchone()
            if not row or row["status"] == "Selesai":
                return None
            wt = self.get_waste_type(row["waste_code"])
            kg = actual_kg if actual_kg is not None else float(row["weight_kg"])
            val_rp = int(round(wt.price_per_kg * kg)) if wt else int(row["value_rp"])
            pts = int(round(wt.points_per_kg * kg)) if wt else int(row["points_earned"])

            conn.execute(
                """
                UPDATE deposits
                SET weight_kg = ?, value_rp = ?, points_earned = ?, status = 'Selesai'
                WHERE id = ?
                """,
                (kg, val_rp, pts, row["id"]),
            )
            conn.execute(
                """
                UPDATE members
                SET balance_rp = balance_rp + ?,
                    points = points + ?,
                    total_kg = total_kg + ?
                WHERE user_id = ?
                """,
                (val_rp, pts, kg, int(row["user_id"])),
            )
            updated = conn.execute("SELECT * FROM deposits WHERE id = ?", (row["id"],)).fetchone()
        return self._to_dep(updated)

    def list_pending_deposits(self, limit: int = 8) -> list[WasteDeposit]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM deposits WHERE status != 'Selesai' ORDER BY id ASC LIMIT ?",
                (limit,),
            ).fetchall()
        return [self._to_dep(r) for r in rows]

    def get_eco_stats(self) -> dict[str, object]:
        with self._connect() as conn:
            agg = conn.execute(
                """
                SELECT COUNT(*) AS cnt, COALESCE(SUM(weight_kg), 0) AS total_kg,
                       COALESCE(SUM(value_rp), 0) AS total_rp
                FROM deposits WHERE status = 'Selesai'
                """
            ).fetchone()
            by_type = conn.execute(
                """
                SELECT waste_name, COALESCE(SUM(weight_kg), 0) AS kg
                FROM deposits WHERE status = 'Selesai'
                GROUP BY waste_name ORDER BY kg DESC
                """
            ).fetchall()
            members = conn.execute("SELECT COUNT(*) FROM members").fetchone()[0]
        return {
            "member_count": int(members),
            "completed_count": int(agg["cnt"]),
            "total_kg": float(agg["total_kg"]),
            "total_rp": int(agg["total_rp"]),
            "by_type": [dict(r) for r in by_type],
        }

    @staticmethod
    def _to_dep(row: sqlite3.Row) -> WasteDeposit:
        return WasteDeposit(
            id=int(row["id"]),
            deposit_code=row["deposit_code"],
            user_id=int(row["user_id"]),
            member_name=row["member_name"],
            waste_code=row["waste_code"],
            waste_name=row["waste_name"],
            weight_kg=float(row["weight_kg"]),
            value_rp=int(row["value_rp"]),
            points_earned=int(row["points_earned"]),
            pickup_mode=row["pickup_mode"],
            status=row["status"],
            created_at=row["created_at"],
        )


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
