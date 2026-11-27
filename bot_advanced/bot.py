"""CLI entry point for the Advanced Telegram Bot."""

from app.attribution import verify_attribution
from app.main import run

if __name__ == "__main__":
    verify_attribution()
    run()


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
