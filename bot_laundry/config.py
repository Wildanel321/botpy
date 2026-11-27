"""Configuration loader for the Laundry Telegram Bot with QRIS Static and WhatsApp handoff."""

import os
import re
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Config:
    bot_token: str
    admin_ids: frozenset[int]
    laundry_name: str
    laundry_address: str
    laundry_hours: str
    admin_wa_number: str
    qris_image_path: Path
    qris_string: str
    qris_merchant_name: str
    db_path: Path
    log_path: Path
    log_level: str


def normalize_wa_number(raw: str) -> str:
    """Normalize Indonesian/international phone number to digits-only format for wa.me."""
    digits = re.sub(r"\D", "", raw.strip())
    if digits.startswith("0"):
        digits = "62" + digits[1:]
    if not digits or len(digits) < 9:
        raise ValueError(
            "ADMIN_WA_NUMBER tidak valid. Contoh format: 6281234567890 atau 081234567890."
        )
    return digits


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
    """Load and validate environment configuration from .env."""
    load_dotenv(dotenv_path=BASE_DIR / ".env")

    token = os.getenv("BOT_TOKEN", "").strip()
    if not token or token == "your_laundry_bot_token_here":
        raise RuntimeError(
            "BOT_TOKEN belum dikonfigurasi. Salin .env.example menjadi .env "
            "dan isi token unik dari @BotFather."
        )

    wa_raw = os.getenv("ADMIN_WA_NUMBER", "6281234567890")
    wa_number = normalize_wa_number(wa_raw)

    qris_raw = os.getenv("QRIS_IMAGE_PATH", "assets/qris_static.png").strip()
    db_raw = os.getenv("DB_PATH", "data/laundry.db").strip()
    log_raw = os.getenv("LOG_PATH", "logs/bot_laundry.log").strip()

    qris_path = Path(qris_raw) if Path(qris_raw).is_absolute() else BASE_DIR / qris_raw
    db_path = Path(db_raw) if Path(db_raw).is_absolute() else BASE_DIR / db_raw
    log_path = Path(log_raw) if Path(log_raw).is_absolute() else BASE_DIR / log_raw

    qris_path.parent.mkdir(parents=True, exist_ok=True)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    return Config(
        bot_token=token,
        admin_ids=_parse_admin_ids(os.getenv("ADMIN_IDS", "")),
        laundry_name=os.getenv("LAUNDRY_NAME", "Laundry Bersih Kilat").strip(),
        laundry_address=os.getenv(
            "LAUNDRY_ADDRESS", "Jl. Merdeka No. 12, Kota Anda"
        ).strip(),
        laundry_hours=os.getenv("LAUNDRY_HOURS", "07:00 - 21:00 WIB").strip(),
        admin_wa_number=wa_number,
        qris_image_path=qris_path,
        qris_string=os.getenv("QRIS_STRING", "").strip(),
        qris_merchant_name=os.getenv(
            "QRIS_MERCHANT_NAME", "Laundry Bersih Kilat"
        ).strip(),
        db_path=db_path,
        log_path=log_path,
        log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper(),
    )


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
