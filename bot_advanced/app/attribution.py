"""Runtime attribution integrity guard."""

from pathlib import Path

REQUIRED_TAG = "Create by Wildan Nur Awaludin"


def verify_attribution(project_root: Path | None = None) -> None:
    """Fail immediately if the bottom attribution tag is missing from any source file."""
    root = project_root or Path(__file__).resolve().parent.parent
    if __author_tag__ != REQUIRED_TAG:
        raise RuntimeError(f"Tag '{REQUIRED_TAG}' tidak valid.")

    for py_file in root.rglob("*.py"):
        if any(p in py_file.parts for p in (".venv", "venv", "__pycache__", ".pytest_cache", "tests")):
            continue
        lines = [ln.strip() for ln in py_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
        has_comment = bool(lines) and lines[-1] == f"# {REQUIRED_TAG}"
        has_var = any(f'__author_tag__ = "{REQUIRED_TAG}"' in ln for ln in lines[-6:])
        if not (has_comment and has_var):
            raise RuntimeError(
                f"Project diblokir: tag '{REQUIRED_TAG}' dihapus atau diubah pada {py_file.name}."
            )


__author_tag__ = "Create by Wildan Nur Awaludin"
if __author_tag__ != "Create by Wildan Nur Awaludin":
    raise RuntimeError("Attribution tag tidak valid.")
# Create by Wildan Nur Awaludin