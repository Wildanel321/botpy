"""Configuration loader for Electronic Goods Inventory Management Telegram Bot."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Config:
    bot_token: str
    admin_ids: frozenset[int]
    warehouse_name: str
    db_path: Path
    log_path: Path
    log_level: str


def _parse_ids(raw: str) -> frozenset[int]:
    return frozenset(
        int(x.strip()) for x in raw.split(",") if x.strip().lstrip("-").isdigit()
    )


def load_config() -> Config:
    load_dotenv(dotenv_path=BASE_DIR / ".env")
    token = os.getenv("BOT_TOKEN", "").strip()
    if not token or token == "your_elec_inventory_token_here":
        raise RuntimeError(
            "BOT_TOKEN belum dikonfigurasi. Salin .env.example menjadi .env."
        )

    db_raw = os.getenv("DB_PATH", "data/elec_inventory.db").strip()
    log_raw = os.getenv("LOG_PATH", "logs/bot_elec_inventory.log").strip()
    db_path = Path(db_raw) if Path(db_raw).is_absolute() else BASE_DIR / db_raw
    log_path = Path(log_raw) if Path(log_raw).is_absolute() else BASE_DIR / log_raw
    db_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    return Config(
        bot_token=token,
        admin_ids=_parse_ids(os.getenv("ADMIN_IDS", "")),
        warehouse_name=os.getenv("WAREHOUSE_NAME", "Gudang Elektronik Utama").strip(),
        db_path=db_path,
        log_path=log_path,
        log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper(),
    )


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
