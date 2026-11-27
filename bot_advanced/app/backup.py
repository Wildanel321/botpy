"""Database backup utility with compression, integrity checksum, and retention."""

import gzip
import hashlib
import logging
import os
import shutil
import sqlite3
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

logger = logging.getLogger("bot_advanced.backup")


@dataclass(frozen=True)
class BackupResult:
    file_path: Path
    size_bytes: int
    sha256: str
    backend: str
    created_at: str


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _prune_old_backups(backup_dir: Path, retention: int) -> int:
    if retention <= 0:
        return 0
    files = sorted(
        backup_dir.glob("backup_*.gz"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    removed = 0
    for stale in files[retention:]:
        stale.unlink(missing_ok=True)
        removed += 1
    return removed


def create_backup(settings, repo) -> BackupResult:
    """Create a compressed backup for SQLite or PostgreSQL and enforce retention."""
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    settings.backup_dir.mkdir(parents=True, exist_ok=True)

    if repo.backend_name == "sqlite":
        raw_copy = settings.backup_dir / f"backup_{timestamp}.db"
        gz_path = settings.backup_dir / f"backup_{timestamp}.db.gz"
        # SQLite online backup API creates a consistent snapshot without blocking writes.
        src = sqlite3.connect(repo.sqlite_path)
        dst = sqlite3.connect(raw_copy)
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()

        with raw_copy.open("rb") as f_in, gzip.open(gz_path, "wb") as f_out:
            shutil.copyfileobj(f_in, f_out)
        raw_copy.unlink(missing_ok=True)
    else:
        parsed = urlparse(settings.database_url)
        gz_path = settings.backup_dir / f"backup_{timestamp}.sql.gz"
        env = os.environ.copy()
        if parsed.password:
            env["PGPASSWORD"] = parsed.password

        cmd = [
            "pg_dump",
            "-h",
            parsed.hostname or "localhost",
            "-p",
            str(parsed.port or 5432),
            "-U",
            parsed.username or "postgres",
            "-d",
            parsed.path.lstrip("/"),
        ]
        proc = subprocess.run(cmd, env=env, capture_output=True, check=False)
        if proc.returncode != 0:
            err_msg = proc.stderr.decode("utf-8", errors="replace")
            raise RuntimeError(f"pg_dump gagal: {err_msg}")
        with gzip.open(gz_path, "wb") as f_out:
            f_out.write(proc.stdout)

    checksum = _sha256_file(gz_path)
    size_bytes = gz_path.stat().st_size
    pruned = _prune_old_backups(settings.backup_dir, settings.backup_retention)
    repo.record_backup(
        file_name=gz_path.name,
        size_bytes=size_bytes,
        sha256=checksum,
        backend=repo.backend_name,
    )
    logger.info(
        "Backup selesai: %s (%d bytes, pruned=%d)", gz_path.name, size_bytes, pruned
    )
    return BackupResult(
        file_path=gz_path,
        size_bytes=size_bytes,
        sha256=checksum,
        backend=repo.backend_name,
        created_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
    )


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin
