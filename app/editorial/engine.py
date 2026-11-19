"""Editorial planning and validated chapter generation."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.knowledge.providers import (
    ContentProvider, EditorialPrompt, ProviderUnavailableError,
)
from app.editorial.validation import has_substantive_content
from app.models import Chapter, EditorialProject, RightsRecord, Source

PLAN_SECTIONS = [
    ("Fundamentos de {topic}", ["Conceitos essenciais", "Vocabulário e contexto"]),
    ("Princípios e métodos de {topic}", ["Abordagens principais", "Como avaliar decisões"]),
    ("Aplicação prática de {topic}", ["Preparação de um caso", "Etapas de execução"]),
    ("Consolidação e próximos passos", ["Revisão do aprendizado", "Plano de continuidade"]),
]


class ChapterGenerationError(RuntimeError):
    def __init__(self, message: str, status_code: int):
        super().__init__(message)
        self.status_code = status_code


def create_project(
    session: Session,
    *,
    title: str,
    audience: str,
    difficulty: str,
    learning_objective: str,
    main_topic: str,
    source_ids: list[int] | None = None,
) -> EditorialProject:
    selected_ids = list(dict.fromkeys(source_ids or []))
    sources = session.scalars(select(Source.id).where(Source.id.in_(selected_ids))).all() if selected_ids else []
    if len(sources) != len(selected_ids):
        raise ValueError("Uma ou mais fontes selecionadas não existem.")
    project = EditorialProject(
        title=title.strip(), audience=audience.strip(), difficulty=difficulty,
        learning_objective=learning_objective.strip(), main_topic=main_topic.strip(),
        source_ids=selected_ids,
    )
    session.add(project)
    session.flush()
    for source_id in selected_ids:
        session.add(RightsRecord(project_id=project.id, source_id=source_id))
    for position, (title_template, sections) in enumerate(PLAN_SECTIONS, start=1):
        session.add(Chapter(
            project_id=project.id, position=position,
            title=title_template.format(topic=main_topic.strip()),
            sections=[section.format(topic=main_topic.strip()) for section in sections],
            source_ids=selected_ids,
            references=[],
        ))
    session.commit()
    session.refresh(project)
    return project


def generate_chapters(
    session: Session, project: EditorialProject, provider: ContentProvider
) -> int:
    """Generate and validate every chapter before persisting any provider output."""
    if not project.chapters:
        raise ChapterGenerationError("O projeto não possui capítulos para gerar.", 409)

    generated: list[tuple[Chapter, str]] = []
    for chapter in project.chapters:
        if not chapter.sections:
            raise ChapterGenerationError(
                f"O capítulo “{chapter.title}” não possui seções para gerar.", 409
            )
        section_content: list[str] = []
        for section in chapter.sections:
            prompt = EditorialPrompt(
                topic=project.main_topic,
                audience=project.audience,
                difficulty=project.difficulty,
                objective=project.learning_objective,
                chapter_title=chapter.title,
                section=section,
            )
            try:
                response = provider.generate(prompt)
            except ProviderUnavailableError as exc:
                raise ChapterGenerationError(
                    f"Provedor de IA indisponível no capítulo “{chapter.title}”: {exc}", 503
                ) from exc
            except Exception as exc:
                raise ChapterGenerationError(
                    f"Falha do provedor de IA no capítulo “{chapter.title}” "
                    f"({type(exc).__name__}).",
                    502,
                ) from exc
            if not isinstance(response, str) or not response.strip():
                raise ChapterGenerationError(
                    f"O provedor de IA retornou conteúdo vazio para o capítulo “{chapter.title}”.", 502
                )
            section_content.append(f"{section}\n\n{response.strip()}")
        content = "\n\n".join(section_content).strip()
        if not has_substantive_content(content, chapter.title, chapter.sections):
            raise ChapterGenerationError(
                f"O provedor de IA não produziu conteúdo substancial para o capítulo “{chapter.title}”.",
                502,
            )
        generated.append((chapter, content))

    for chapter, content in generated:
        chapter.content = content
        chapter.provenance = (
            f"Provedor de IA “{provider.name}”; conteúdo sujeito a revisão humana."
        )
    project.status = "draft"
    project.approved_for_commercial = False
    session.commit()
    return len(generated)
