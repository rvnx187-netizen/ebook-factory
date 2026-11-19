"""Read-only recursive inventory, hashing, de-duplication, and extraction."""

from __future__ import annotations

import hashlib
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from sqlalchemy.orm import Session

from app.config import EXCLUDED_DIRS, MAX_FILE_BYTES, SUPPORTED_EXTENSIONS, TEMPORARY_SUFFIXES
from app.ingestion.extractors import extract_document
from app.models import Source
from app.repositories.source_repository import (
    find_source_by_path, primary_hash_index, save_extracted_content,
)
from app.security import is_within_directory, validate_directory

ProgressCallback = Callable[[int, int, str], None]


def sha256_file(path: Path, cancel_event: threading.Event | None = None) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            if cancel_event and cancel_event.is_set():
                raise InterruptedError("Importação cancelada.")
            digest.update(chunk)
    return digest.hexdigest()


def _iter_files(root: Path, traversal_errors: list[OSError]):
    for current, dirs, filenames in os.walk(
        root, topdown=True, followlinks=False, onerror=traversal_errors.append
    ):
        base = Path(current)
        dirs[:] = [
            name for name in dirs
            if name.casefold() not in EXCLUDED_DIRS
            and not (base / name).is_symlink()
            and is_within_directory(base / name, root)
        ]
        for filename in filenames:
            path = base / filename
            if (
                path.suffix.casefold() in SUPPORTED_EXTENSIONS
                and path.suffix.casefold() not in TEMPORARY_SUFFIXES
                and not filename.startswith("~$")
                and not path.is_symlink()
                and is_within_directory(path, root)
            ):
                yield path


def import_directory(
    session: Session,
    root_path: str | Path,
    *,
    progress: ProgressCallback | None = None,
    cancel_event: threading.Event | None = None,
    reprocess: bool = False,
) -> dict:
    """Index and extract supported files. Original files are only read, never modified."""
    root = validate_directory(root_path)
    traversal_errors: list[OSError] = []
    paths = list(_iter_files(root, traversal_errors))
    counts = {
        "discovered": len(paths), "processed": 0, "extracted": 0, "duplicates": 0,
        "empty": 0, "failed": 0, "skipped": 0, "ocr_required": 0, "too_large": 0,
        "directories_failed": len(traversal_errors),
    }
    known_hashes = primary_hash_index(session)
    for index, path in enumerate(paths, start=1):
        if cancel_event and cancel_event.is_set():
            raise InterruptedError("Importação cancelada pelo usuário.")
        if progress:
            progress(index - 1, len(paths), path.name)
        try:
            stat = path.stat()
            modified = datetime.fromtimestamp(stat.st_mtime, timezone.utc)
            existing = find_source_by_path(session, path)
            digest = sha256_file(path, cancel_event)
            unchanged_modified = None
            if existing is not None:
                unchanged_modified = (
                    existing.modified_at.replace(tzinfo=timezone.utc)
                    if existing.modified_at.tzinfo is None else existing.modified_at
                )
            unchanged = (
                existing is not None and existing.size_bytes == stat.st_size
                and unchanged_modified == modified
                and existing.sha256 == digest
                and existing.process_status in {"completed", "empty", "no_text", "ocr_required"}
            )
            if unchanged and not reprocess:
                counts["skipped"] += 1
                counts["processed"] += 1
                continue
            duplicate_id = known_hashes.get(digest)
            source = existing or Source(
                name=path.name, path=str(path), extension=path.suffix.casefold(), size_bytes=stat.st_size,
                modified_at=modified, sha256=digest, process_status="pending",
            )
            source.name = path.name
            source.extension = path.suffix.casefold()
            source.size_bytes = stat.st_size
            source.modified_at = modified
            source.sha256 = digest
            source.duplicate_of_id = duplicate_id if duplicate_id != source.id else None
            source.error_message = None
            if source not in session:
                session.add(source)
            session.flush()
            known_hashes.setdefault(digest, source.id)
            if source.duplicate_of_id:
                counts["duplicates"] += 1
            if stat.st_size == 0:
                source.process_status = "empty"
                counts["empty"] += 1
                save_extracted_content(session, source.id, "", "empty", ["Arquivo vazio."])
            elif stat.st_size > MAX_FILE_BYTES:
                source.process_status = "too_large"
                source.error_message = f"Arquivo excede o limite configurado de {MAX_FILE_BYTES // (1024 * 1024)} MB."
                save_extracted_content(session, source.id, "", "too_large", [source.error_message])
                counts["too_large"] += 1
            else:
                result = extract_document(path)
                source.process_status = result.status
                save_extracted_content(session, source.id, result.text, result.status, result.warnings)
                if result.status == "completed":
                    counts["extracted"] += 1
                elif result.status == "ocr_required":
                    counts["ocr_required"] += 1
                else:
                    counts["empty"] += 1
            counts["processed"] += 1
            session.commit()
        except InterruptedError:
            session.rollback()
            raise
        except Exception as exc:
            session.rollback()
            source = find_source_by_path(session, path)
            if source is None:
                try:
                    stat = path.stat()
                    source = Source(
                        name=path.name, path=str(path), extension=path.suffix.casefold(),
                        size_bytes=stat.st_size,
                        modified_at=datetime.fromtimestamp(stat.st_mtime, timezone.utc),
                    )
                    session.add(source)
                    session.flush()
                except OSError as metadata_error:
                    source = Source(
                        name=path.name, path=str(path), extension=path.suffix.casefold(),
                        size_bytes=0, modified_at=datetime.now(timezone.utc),
                        process_status="failed",
                        error_message=f"Metadados inacessíveis: {type(metadata_error).__name__}: {metadata_error}"[:1000],
                    )
                    session.add(source)
                    session.commit()
                    counts["failed"] += 1
                    counts["processed"] += 1
                    continue
            source.process_status = "failed"
            source.error_message = f"{type(exc).__name__}: {exc}"[:1000]
            session.commit()
            counts["failed"] += 1
            counts["processed"] += 1
    if progress:
        progress(len(paths), len(paths), "Importação concluída")
    return counts
