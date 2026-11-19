"""Queries and persistence operations for source documents."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ExtractedContent, Source


def get_source(session: Session, source_id: int) -> Source | None:
    return session.get(Source, source_id)


def find_source_by_path(session: Session, path: str | Path) -> Source | None:
    return session.scalar(select(Source).where(Source.path == str(path)))


def list_sources(session: Session, search: str = "", limit: int = 1000) -> list[Source]:
    statement = select(Source).order_by(Source.created_at.desc())
    if search.strip():
        statement = statement.where(Source.name.ilike(f"%{search.strip()[:120]}%"))
    return list(session.scalars(statement.limit(limit)))


def get_extracted_content(session: Session, source_id: int) -> ExtractedContent | None:
    return session.scalar(
        select(ExtractedContent).where(ExtractedContent.source_id == source_id)
    )


def primary_hash_index(session: Session) -> dict[str, int]:
    return {
        source.sha256: source.id
        for source in session.scalars(
            select(Source).where(Source.sha256 != "", Source.duplicate_of_id.is_(None))
        )
    }


def save_extracted_content(
    session: Session, source_id: int, text: str, status: str, warnings: list[str]
) -> None:
    content = get_extracted_content(session, source_id)
    if content is None:
        content = ExtractedContent(source_id=source_id)
        session.add(content)
    content.text = text
    content.extraction_status = status
    content.warnings = warnings
