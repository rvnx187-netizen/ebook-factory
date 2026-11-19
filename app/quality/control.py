"""Automated structural, provenance, rights, and PDF validation."""

from __future__ import annotations

from pathlib import Path

import pymupdf as fitz
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.editorial.validation import has_substantive_content
from app.models import EditorialProject, Product, RightsRecord


def inspect_project(session: Session, project: EditorialProject) -> dict:
    issues: list[dict] = []
    if not project.title.strip():
        issues.append({"severity": "error", "code": "project_title", "message": "Título do projeto ausente."})
    if not project.audience.strip() or not project.learning_objective.strip() or not project.main_topic.strip():
        issues.append({"severity": "error", "code": "project_brief", "message": "Briefing editorial incompleto."})
    if not project.chapters:
        issues.append({"severity": "error", "code": "no_chapters", "message": "O projeto não possui capítulos."})
    normalized_titles: set[str] = set()
    for chapter in project.chapters:
        key = " ".join(chapter.title.casefold().split())
        if not key:
            issues.append({"severity": "error", "code": "empty_title", "chapter_id": chapter.id, "message": "Capítulo sem título."})
        elif key in normalized_titles:
            issues.append({"severity": "error", "code": "duplicate_title", "chapter_id": chapter.id, "message": f"Título duplicado: {chapter.title}"})
        normalized_titles.add(key)
        if not chapter.content.strip():
            issues.append({"severity": "error", "code": "empty_chapter", "chapter_id": chapter.id, "message": f"Capítulo vazio: {chapter.title}"})
        elif not has_substantive_content(chapter.content, chapter.title, chapter.sections or []):
            issues.append({
                "severity": "error", "code": "incomplete_chapter",
                "chapter_id": chapter.id,
                "message": f"Conteúdo ausente, insuficiente ou limitado ao título/seções: {chapter.title}",
            })
        if not chapter.provenance.strip():
            issues.append({"severity": "error", "code": "missing_provenance", "chapter_id": chapter.id, "message": f"Procedência ausente: {chapter.title}"})
        if not chapter.references:
            issues.append({"severity": "warning", "code": "missing_references", "chapter_id": chapter.id, "message": f"Revise as referências de: {chapter.title}"})
    fingerprints: set[str] = set()
    for chapter in project.chapters:
        normalized = " ".join(chapter.content.casefold().split())
        if normalized and normalized in fingerprints:
            issues.append({"severity": "error", "code": "repeated_content", "chapter_id": chapter.id, "message": "Conteúdo integral repetido em mais de um capítulo."})
        fingerprints.add(normalized)
    rights = session.scalars(
        select(RightsRecord).where(RightsRecord.project_id == project.id)
    ).all()
    for record in rights:
        if not record.human_approved or record.rights_status in {"unknown", "protected"} or not record.commercial_allowed:
            issues.append({
                "severity": "error", "code": "rights_not_cleared",
                "message": f"Direitos da fonte {record.source_id} não liberados para uso comercial.",
            })
    errors = sum(issue["severity"] == "error" for issue in issues)
    score = max(0, 100 - errors * 20 - sum(issue["severity"] == "warning" for issue in issues) * 5)
    return {"passed": errors == 0, "score": score, "issues": issues}


def validate_pdf(path: str | Path) -> dict:
    try:
        with fitz.open(path) as document:
            if not document.is_pdf or document.page_count < 1:
                return {"valid": False, "pages": 0, "error": "PDF sem páginas válidas."}
            text = "\n".join(page.get_text("text") for page in document)
            return {"valid": True, "pages": document.page_count, "has_text": bool(text.strip())}
    except (OSError, RuntimeError, ValueError) as exc:
        return {"valid": False, "pages": 0, "error": f"{type(exc).__name__}: {exc}"}


def validate_product_files(session: Session, project: EditorialProject) -> list[dict]:
    results = []
    for product in session.scalars(select(Product).where(Product.project_id == project.id)):
        result = validate_pdf(Path(product.file_path))
        results.append({"product_id": product.id, **result})
    return results
