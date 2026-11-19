"""Local application settings."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

APP_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(APP_ROOT / ".env")


def _configured_path(variable: str, default: Path) -> Path:
    value = os.getenv(variable)
    if not value:
        return default.resolve()
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = APP_ROOT / path
    return path.resolve()


DATA_DIR = _configured_path("EBOOK_FACTORY_DATA_DIR", APP_ROOT / "data")
EXPORT_DIR = _configured_path("EBOOK_FACTORY_EXPORT_DIR", APP_ROOT / "exports")
DATABASE_URL = f"sqlite:///{(DATA_DIR / 'ebook_factory.db').as_posix()}"
MAX_FILE_BYTES = max(1, int(os.getenv("EBOOK_FACTORY_MAX_FILE_MB", "100"))) * 1024 * 1024
EXCLUDED_DIRS = {
    item.strip().casefold()
    for item in os.getenv(
        "EBOOK_FACTORY_EXCLUDED_DIRS",
        ".git,.venv,venv,node_modules,__pycache__,$RECYCLE.BIN,System Volume Information",
    ).split(",")
    if item.strip()
}
SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".pptx", ".xlsx", ".txt"}
TEMPORARY_SUFFIXES = {".tmp", ".temp", ".part", ".crdownload", ".download", ".bak", ".swp"}
