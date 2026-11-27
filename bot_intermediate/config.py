"""Configuration loader for the Intermediate Telegram Bot."""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Config:
    bot_token: str
    admin_ids: frozenset[int]
    db_path: Path
    log_path: Path
    log_level: str


def _parse_admin_ids(raw: str) -> frozenset[int]:
    ids: set[int] = set()
    for part in raw.split(","):
        cleaned = part.strip()
        if not cleaned:
            continue
        if not cleaned.lstrip("-").isdigit():
            raise ValueError(f"ADMIN_IDS tidak valid: '{cleaned}' bukan angka.")
        ids.add(int(cleaned))
    return frozenset(ids)


def load_config() -> Config:
    """Load and validate environment settings from .env."""
    load_dotenv(dotenv_path=BASE_DIR / ".env")

    token = os.getenv("BOT_TOKEN", "").strip()
    if not token or token == "your_intermediate_bot_token_here":
        raise RuntimeError(
            "BOT_TOKEN belum dikonfigurasi. Salin .env.example menjadi .env "
            "dan isi token dari @BotFather."
        )

    admin_ids = _parse_admin_ids(os.getenv("ADMIN_IDS", ""))
    db_raw = os.getenv("DB_PATH", "data/bot_intermediate.db").strip()
    log_raw = os.getenv("LOG_PATH", "logs/bot_intermediate.log").strip()
    log_level = os.getenv("LOG_LEVEL", "INFO").strip().upper()

    db_path = Path(db_raw) if Path(db_raw).is_absolute() else BASE_DIR / db_raw
    log_path = Path(log_raw) if Path(log_raw).is_absolute() else BASE_DIR / log_raw

    db_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    return Config(
        bot_token=token,
        admin_ids=admin_ids,
        db_path=db_path,
        log_path=log_path,
        log_level=log_level,
    )


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
