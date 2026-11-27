"""Admin, user registration, and input validation helpers."""

from typing import Optional

from telegram import Update

from config import Config
from database import Database, UserRecord


def is_admin(user_id: int, config: Config, db: Database) -> bool:
    """Check admin privilege from .env ADMIN_IDS first, then database role."""
    if user_id in config.admin_ids:
        return True
    record = db.get_user(user_id)
    return record is not None and record.role == "admin"


def validate_registered_user(
    update: Update, db: Database
) -> Optional[UserRecord]:
    """Return the registered UserRecord if the sender exists and is active."""
    user = update.effective_user
    if user is None or user.is_bot:
        return None
    return db.get_user(user.id)


def validate_broadcast_payload(text: str) -> tuple[bool, str]:
    """Validate broadcast text length against Telegram's 4096-character limit."""
    cleaned = text.strip()
    if not cleaned:
        return False, "Pesan broadcast tidak boleh kosong."
    if len(cleaned) > 4096:
        return (
            False,
            f"Pesan terlalu panjang ({len(cleaned)} karakter). Maksimal 4096 karakter.",
        )
    return True, cleaned


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
