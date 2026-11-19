"""Input and filesystem safety checks."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import HTTPException

from app.config import SUPPORTED_EXTENSIONS


def validate_directory(value: str | Path) -> Path:
    candidate = Path(value).expanduser()
    if candidate.is_symlink():
        raise HTTPException(status_code=400, detail="Links simbólicos não podem ser usados como raiz.")
    try:
        resolved = candidate.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail="A pasta selecionada não está acessível.") from exc
    if not resolved.is_dir():
        raise HTTPException(status_code=400, detail="O caminho selecionado não é uma pasta.")
    return resolved


def is_within_directory(path: Path, root: Path) -> bool:
    try:
        return os.path.commonpath((str(path.resolve()), str(root.resolve()))) == str(root.resolve())
    except (OSError, ValueError, RuntimeError):
        return False


def validate_source_file(path: Path, root: Path) -> bool:
    if path.suffix.casefold() not in SUPPORTED_EXTENSIONS or path.is_symlink():
        return False
    return is_within_directory(path, root)


def safe_output_name(value: str) -> str:
    cleaned = "".join(char for char in value if char.isalnum() or char in " -_").strip()
    cleaned = "-".join(cleaned.split())
    if not cleaned or cleaned in {".", ".."}:
        raise ValueError("O título não contém um nome de arquivo válido.")
    return cleaned[:100]
