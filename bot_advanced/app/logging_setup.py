"""Structured JSON logging with automatic bot token redaction."""

import json
import logging
import re
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path

BOT_TOKEN_PATTERN = re.compile(r"\b\d{6,15}:[A-Za-z0-9_-]{20,}\b")


class TokenRedactionFilter(logging.Filter):
    """Scrub Telegram bot tokens from log messages and exception strings."""

    def __init__(self, secret_token: str = "") -> None:
        super().__init__()
        self.secret_token = secret_token

    def _redact(self, text: str) -> str:
        if self.secret_token and self.secret_token in text:
            text = text.replace(self.secret_token, "[REDACTED_TOKEN]")
        return BOT_TOKEN_PATTERN.sub("[REDACTED_TOKEN]", text)

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = self._redact(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    self._redact(a) if isinstance(a, str) else a for a in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: (self._redact(v) if isinstance(v, str) else v)
                    for k, v in record.args.items()
                }
        return True


class JsonFormatter(logging.Formatter):
    """Format log records as single-line JSON objects for log aggregators."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if hasattr(record, "event"):
            payload["event"] = getattr(record, "event")
        if hasattr(record, "meta"):
            payload["meta"] = getattr(record, "meta")
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(log_dir: Path, log_level: str, bot_token: str) -> None:
    """Initialize structured JSON file logging and readable console output."""
    log_dir.mkdir(parents=True, exist_ok=True)
    level = getattr(logging, log_level, logging.INFO)
    redactor = TokenRedactionFilter(secret_token=bot_token)

    json_handler = RotatingFileHandler(
        log_dir / "bot_advanced.jsonl",
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    json_handler.setFormatter(JsonFormatter())
    json_handler.addFilter(redactor)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(
        logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")
    )
    console_handler.addFilter(redactor)

    root = logging.getLogger()
    root.setLevel(level)
    root.handlers.clear()
    root.addHandler(json_handler)
    root.addHandler(console_handler)

    # Suppress verbose httpx request URLs that include the bot token path.
    logging.getLogger("httpx").setLevel(logging.WARNING)


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
