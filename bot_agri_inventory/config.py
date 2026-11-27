"""Configuration loader for the Agricultural Inventory Auto-Reply Q&A Bot."""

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
    kb_path: Path
    log_path: Path
    log_level: str
    min_confidence: float
    group_reply_all: bool
    ai_mode: str
    ai_base_url: str
    ai_model: str
    ai_api_key: str
    ai_timeout_sec: float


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
    """Load settings from .env with safe local-first defaults."""
    load_dotenv(dotenv_path=BASE_DIR / ".env")

    token = os.getenv("BOT_TOKEN", "").strip()
    if not token or token == "your_agri_bot_token_here":
        raise RuntimeError(
            "BOT_TOKEN belum dikonfigurasi. Salin .env.example menjadi .env "
            "dan isi token unik dari @BotFather."
        )

    db_raw = os.getenv("DB_PATH", "data/agri_inventory.db").strip()
    kb_raw = os.getenv("KB_PATH", "knowledge/agri_kb.json").strip()
    log_raw = os.getenv("LOG_PATH", "logs/bot_agri.log").strip()

    db_path = Path(db_raw) if Path(db_raw).is_absolute() else BASE_DIR / db_raw
    kb_path = Path(kb_raw) if Path(kb_raw).is_absolute() else BASE_DIR / kb_raw
    log_path = Path(log_raw) if Path(log_raw).is_absolute() else BASE_DIR / log_raw

    db_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    ai_mode = os.getenv("AI_MODE", "none").strip().lower()
    if ai_mode not in {"none", "ollama", "openai_compat"}:
        raise ValueError("AI_MODE harus bernilai 'none', 'ollama', atau 'openai_compat'.")

    return Config(
        bot_token=token,
        admin_ids=_parse_admin_ids(os.getenv("ADMIN_IDS", "")),
        db_path=db_path,
        kb_path=kb_path,
        log_path=log_path,
        log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper(),
        min_confidence=float(os.getenv("MIN_CONFIDENCE", "0.18")),
        group_reply_all=os.getenv("GROUP_REPLY_ALL", "false").strip().lower() == "true",
        ai_mode=ai_mode,
        ai_base_url=os.getenv("AI_BASE_URL", "http://localhost:11434").strip().rstrip("/"),
        ai_model=os.getenv("AI_MODEL", "qwen2.5:1.5b").strip(),
        ai_api_key=os.getenv("AI_API_KEY", "").strip(),
        ai_timeout_sec=float(os.getenv("AI_TIMEOUT_SEC", "10")),
    )


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
