"""Queries for editorial projects, chapters, rights, and quality history."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Chapter, EditorialProject, QualityCheck, RightsRecord,
)


def get_project(session: Session, project_id: int) -> EditorialProject | None:
    return session.get(EditorialProject, project_id)


def list_projects(session: Session) -> list[EditorialProject]:
    return list(session.scalars(
        select(EditorialProject).order_by(EditorialProject.updated_at.desc())
    ))


def get_chapter(session: Session, chapter_id: int) -> Chapter | None:
    return session.get(Chapter, chapter_id)


def get_project_rights(session: Session, project_id: int, source_id: int) -> RightsRecord | None:
    return session.scalar(select(RightsRecord).where(
        RightsRecord.project_id == project_id, RightsRecord.source_id == source_id
    ))


def latest_quality_check(session: Session, project_id: int) -> QualityCheck | None:
    return session.scalar(
        select(QualityCheck).where(QualityCheck.project_id == project_id)
        .order_by(QualityCheck.created_at.desc())
    )
