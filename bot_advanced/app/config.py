"""Environment configuration for the Advanced Telegram Bot."""

import os
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent


@dataclass(frozen=True)
class Settings:
    bot_token: str
    superadmin_ids: frozenset[int]
    database_url: str
    timezone_name: str
    rate_limit_per_sec: float
    max_retries: int
    retry_base_delay: float
    scheduler_poll_interval: float
    backup_dir: Path
    backup_retention: int
    auto_backup_hours: int
    log_dir: Path
    log_level: str

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone_name)

    @property
    def masked_token(self) -> str:
        if len(self.bot_token) <= 10:
            return "***"
        return f"{self.bot_token[:6]}...{self.bot_token[-4:]}"

    def __repr__(self) -> str:
        return (
            f"Settings(bot_token='{self.masked_token}', "
            f"database_url='{self.safe_database_url}', "
            f"timezone='{self.timezone_name}')"
        )

    @property
    def safe_database_url(self) -> str:
        if "@" in self.database_url and "://" in self.database_url:
            scheme, rest = self.database_url.split("://", 1)
            if "@" in rest:
                _, host_part = rest.split("@", 1)
                return f"{scheme}://***@{host_part}"
        return self.database_url


def _parse_id_set(raw: str) -> frozenset[int]:
    ids: set[int] = set()
    for chunk in raw.split(","):
        item = chunk.strip()
        if not item:
            continue
        if not item.lstrip("-").isdigit():
            raise ValueError(f"SUPERADMIN_IDS harus berisi angka valid, ditemukan: '{item}'")
        ids.add(int(item))
    return frozenset(ids)


def load_settings(env_file: Path | None = None) -> Settings:
    """Load, validate, and normalize settings from environment variables."""
    target_env = env_file or (BASE_DIR / ".env")
    if target_env.exists():
        load_dotenv(dotenv_path=target_env)

    token = os.getenv("BOT_TOKEN", "").strip()
    if not token or token == "your_advanced_bot_token_here":
        raise RuntimeError(
            "BOT_TOKEN belum dikonfigurasi. Salin .env.example menjadi .env "
            "dan isi token unik dari @BotFather."
        )

    superadmin_ids = _parse_id_set(os.getenv("SUPERADMIN_IDS", ""))
    db_url = os.getenv("DATABASE_URL", "sqlite:///data/bot_advanced.db").strip()
    tz_name = os.getenv("TIMEZONE", "Asia/Jakarta").strip()
    try:
        ZoneInfo(tz_name)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"TIMEZONE tidak valid: {tz_name}") from exc

    rate_limit = float(os.getenv("RATE_LIMIT_PER_SEC", "20"))
    if rate_limit <= 0:
        raise ValueError("RATE_LIMIT_PER_SEC harus lebih besar dari 0.")

    max_retries = int(os.getenv("MAX_RETRIES", "3"))
    retry_base_delay = float(os.getenv("RETRY_BASE_DELAY", "1.5"))
    poll_interval = float(os.getenv("SCHEDULER_POLL_INTERVAL", "5"))
    backup_retention = int(os.getenv("BACKUP_RETENTION", "7"))
    auto_backup_hours = int(os.getenv("AUTO_BACKUP_HOURS", "24"))

    backup_raw = os.getenv("BACKUP_DIR", "backups").strip()
    log_raw = os.getenv("LOG_DIR", "logs").strip()
    backup_dir = Path(backup_raw) if Path(backup_raw).is_absolute() else BASE_DIR / backup_raw
    log_dir = Path(log_raw) if Path(log_raw).is_absolute() else BASE_DIR / log_raw

    backup_dir.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)

    return Settings(
        bot_token=token,
        superadmin_ids=superadmin_ids,
        database_url=db_url,
        timezone_name=tz_name,
        rate_limit_per_sec=rate_limit,
        max_retries=max_retries,
        retry_base_delay=retry_base_delay,
        scheduler_poll_interval=poll_interval,
        backup_dir=backup_dir,
        backup_retention=backup_retention,
        auto_backup_hours=auto_backup_hours,
        log_dir=log_dir,
        log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper(),
    )


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
