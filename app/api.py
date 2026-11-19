"""HTTP API and local administrative interface."""

from __future__ import annotations

import threading
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from time import monotonic

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.book.generator import generate_pdf
from app.config import EXPORT_DIR
from app.database import initialize_database, make_engine, make_session_factory
from app.editorial.engine import ChapterGenerationError, create_project, generate_chapters
from app.editorial.validation import has_substantive_content
from app.ingestion.source_manager import import_directory
from app.jobs.queue import JobQueue
from app.knowledge.classifier import (
    analyze_sources, extract_keywords, opportunity_report, repeated_concepts,
)
from app.knowledge.providers import ContentProvider, UnconfiguredContentProvider
from app.models import (
    EditorialProject, Product, ProductionJob, QualityCheck, Source, Topic, utcnow,
)
from app.quality.control import inspect_project, validate_pdf
from app.repositories.catalog_repository import get_product, list_products as list_product_records
from app.repositories.editorial_repository import (
    get_chapter, get_project, get_project_rights, latest_quality_check,
    list_projects as list_project_records,
)
from app.repositories.source_repository import (
    get_extracted_content, get_source, list_sources as list_source_records,
)
from app.security import safe_output_name, validate_directory

APP_DIR = Path(__file__).resolve().parent


class ImportRequest(BaseModel):
    directory: str = Field(min_length=1, max_length=4096)
    reprocess: bool = False


class ProjectRequest(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    audience: str = Field(min_length=1, max_length=240)
    difficulty: str = Field(pattern="^(beginner|intermediate|advanced)$")
    learning_objective: str = Field(min_length=1, max_length=2000)
    main_topic: str = Field(min_length=1, max_length=240)
    source_ids: list[int] = Field(default_factory=list, max_length=100)


class TableBlock(BaseModel):
    title: str = Field(default="Tabela", max_length=160)
    rows: list[list[str]] = Field(min_length=1, max_length=100)


class ChapterUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=240)
    content: str | None = Field(default=None, max_length=100000)
    provenance: str | None = Field(default=None, max_length=2000)
    examples: list[str] | None = Field(default=None, max_length=50)
    code_examples: list[str] | None = Field(default=None, max_length=50)
    tables: list[TableBlock] | None = Field(default=None, max_length=20)
    exercises: list[str] | None = Field(default=None, max_length=50)
    references: list[str] | None = Field(default=None, max_length=100)


class RightsUpdate(BaseModel):
    rights_status: str = Field(pattern="^(own|authorized|general_knowledge|protected|unknown)$")
    commercial_allowed: bool
    human_approved: bool
    reviewed_by: str = Field(min_length=1, max_length=160)
    notes: str = Field(default="", max_length=2000)


class ApprovalRequest(BaseModel):
    approved_by: str = Field(min_length=1, max_length=160)


class ExportRequest(BaseModel):
    template: str = Field(default="midnight", pattern="^(midnight|sage)$")
    commercial: bool = False


def _source_data(source: Source) -> dict:
    return {
        "id": source.id, "name": source.name, "extension": source.extension,
        "size_bytes": source.size_bytes, "modified_at": source.modified_at.isoformat(),
        "sha256": source.sha256, "process_status": source.process_status,
        "error_message": source.error_message, "duplicate_of_id": source.duplicate_of_id,
        "has_text": bool(source.extracted_content and source.extracted_content.text.strip()),
    }


def _chapter_data(chapter: Chapter) -> dict:
    return {
        "id": chapter.id, "position": chapter.position, "title": chapter.title,
        "sections": chapter.sections or [], "content": chapter.content,
        "examples": chapter.examples or [], "exercises": chapter.exercises or [],
        "code_examples": chapter.code_examples or [], "tables": chapter.tables or [],
        "source_ids": chapter.source_ids or [], "references": chapter.references or [],
        "provenance": chapter.provenance,
    }


def _project_data(project: EditorialProject) -> dict:
    return {
        "id": project.id, "title": project.title, "audience": project.audience,
        "difficulty": project.difficulty, "learning_objective": project.learning_objective,
        "main_topic": project.main_topic, "source_ids": project.source_ids or [],
        "status": project.status, "approved_for_commercial": project.approved_for_commercial,
        "created_at": project.created_at.isoformat(),
        "chapters": [_chapter_data(chapter) for chapter in project.chapters],
    }


def _incomplete_chapters(project: EditorialProject) -> list[str]:
    return [
        chapter.title for chapter in project.chapters
        if not has_substantive_content(
            chapter.content or "", chapter.title, chapter.sections or []
        )
    ]


def _job_data(job: ProductionJob) -> dict:
    return {
        "id": job.id, "kind": job.kind, "status": job.status, "progress": job.progress,
        "message": job.message, "error_message": job.error_message,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        "duration_seconds": job.duration_seconds, "created_at": job.created_at.isoformat(),
    }


def create_app(
    database_url: str | None = None,
    export_dir: str | Path | None = None,
    content_provider: ContentProvider | None = None,
) -> FastAPI:
    engine = make_engine(database_url)
    initialize_database(engine)
    sessions = make_session_factory(engine)
    resolved_export_dir = Path(export_dir).resolve() if export_dir else EXPORT_DIR.resolve()
    resolved_export_dir.mkdir(parents=True, exist_ok=True)
    queue = JobQueue(sessions)
    picker_results: dict[str, dict] = {}
    picker_lock = threading.Lock()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        queue.reconcile()
        yield
        queue.shutdown()
        engine.dispose()

    app = FastAPI(title="EBOOK FACTORY", version="1.0.0", lifespan=lifespan)
    app.state.sessions = sessions
    app.state.queue = queue
    app.state.export_dir = resolved_export_dir
    app.state.content_provider = content_provider or UnconfiguredContentProvider()
    app.mount("/static", StaticFiles(directory=APP_DIR / "static"), name="static")

    def get_session(request: Request):
        with request.app.state.sessions() as session:
            yield session

    from fastapi import Depends

    @app.get("/", response_class=HTMLResponse)
    def home():
        return (APP_DIR / "static" / "index.html").read_text(encoding="utf-8")

    @app.get("/api/health")
    def health():
        return {"status": "ok", "app": "EBOOK FACTORY", "version": "1.0.0"}

    @app.get("/api/providers/status")
    def provider_status(request: Request):
        provider = request.app.state.content_provider
        return {"name": provider.name, "configured": provider.configured}

    @app.get("/api/dashboard")
    def dashboard(session: Session = Depends(get_session)):
        return {
            "sources": session.scalar(select(func.count(Source.id))) or 0,
            "extracted": session.scalar(select(func.count(Source.id)).where(Source.process_status == "completed")) or 0,
            "topics": session.scalar(select(func.count(Topic.id))) or 0,
            "projects": session.scalar(select(func.count(EditorialProject.id))) or 0,
            "products": session.scalar(select(func.count(Product.id))) or 0,
            "active_jobs": session.scalar(select(func.count(ProductionJob.id)).where(
                ProductionJob.status.in_(["pending", "processing"])
            )) or 0,
        }

    @app.get("/api/sources")
    def list_sources(search: str = "", session: Session = Depends(get_session)):
        return [_source_data(source) for source in list_source_records(session, search)]

    @app.get("/api/sources/{source_id}/content")
    def source_content(source_id: int, session: Session = Depends(get_session)):
        source = get_source(session, source_id)
        if source is None:
            raise HTTPException(404, "Documento não encontrado.")
        content = get_extracted_content(session, source_id)
        return {
            "source": source.name, "status": content.extraction_status if content else source.process_status,
            "text": content.text if content else "", "warnings": content.warnings if content else [],
            "error": source.error_message,
        }

    @app.post("/api/picker")
    def start_picker():
        picker_id = uuid.uuid4().hex
        with picker_lock:
            picker_results[picker_id] = {"status": "opening"}

        def choose_folder():
            root = None
            try:
                import tkinter
                from tkinter import filedialog

                root = tkinter.Tk()
                root.withdraw()
                root.attributes("-topmost", True)
                selected = filedialog.askdirectory(parent=root, title="Selecione a pasta de documentos")
                result = {"status": "selected", "directory": selected} if selected else {"status": "cancelled"}
            except Exception as exc:
                result = {"status": "failed", "error": f"{type(exc).__name__}: {exc}"}
            finally:
                if root is not None:
                    root.destroy()
            with picker_lock:
                picker_results[picker_id] = result

        threading.Thread(target=choose_folder, name="ebook-folder-picker", daemon=True).start()
        return {"picker_id": picker_id}

    @app.get("/api/picker/{picker_id}")
    def picker_status(picker_id: str):
        with picker_lock:
            result = picker_results.get(picker_id)
        if result is None:
            raise HTTPException(404, "Seletor de pasta expirado.")
        if result["status"] != "opening":
            with picker_lock:
                picker_results.pop(picker_id, None)
        return result

    @app.post("/api/import", status_code=202)
    def start_import(payload: ImportRequest, request: Request):
        root = validate_directory(payload.directory)

        def operation(update, cancel_event):
            with request.app.state.sessions() as session:
                def progress(current: int, total: int, name: str):
                    percent = int(current * 100 / total) if total else 100
                    update(percent, f"{current}/{total} · {name}")
                summary = import_directory(
                    session, root, progress=progress, cancel_event=cancel_event,
                    reprocess=payload.reprocess,
                )
                update(100, f"Importação concluída: {summary['processed']} arquivos.")
                return summary

        job = request.app.state.queue.submit(
            "import", {"directory": str(root), "reprocess": payload.reprocess}, operation
        )
        return _job_data(job)

    @app.get("/api/jobs")
    def list_jobs(session: Session = Depends(get_session)):
        return [_job_data(job) for job in session.scalars(
            select(ProductionJob).order_by(ProductionJob.created_at.desc()).limit(100)
        )]

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel_job(job_id: int, request: Request, session: Session = Depends(get_session)):
        job = session.get(ProductionJob, job_id)
        if job is None:
            raise HTTPException(404, "Tarefa não encontrada.")
        if job.status not in {"pending", "processing"} or not request.app.state.queue.cancel(job_id):
            raise HTTPException(409, "Esta tarefa não pode mais ser cancelada.")
        return {"status": "cancellation_requested"}

    @app.post("/api/knowledge/analyze")
    def analyze_knowledge(session: Session = Depends(get_session)):
        summary = analyze_sources(session)
        summary["opportunities"] = opportunity_report(session)
        summary["repeated_concepts"] = repeated_concepts(session)
        return summary

    @app.get("/api/topics")
    def list_topics(session: Session = Depends(get_session)):
        topics = session.scalars(select(Topic).order_by(Topic.name)).all()
        return [{
            "id": topic.id, "name": topic.name, "difficulty": topic.difficulty,
            "source_count": len(topic.source_links),
            "keywords": extract_keywords(topic.description, 6),
        } for topic in topics]

    @app.post("/api/projects", status_code=201)
    def new_project(payload: ProjectRequest, session: Session = Depends(get_session)):
        try:
            project = create_project(session, **payload.model_dump())
        except ValueError as exc:
            session.rollback()
            raise HTTPException(400, str(exc)) from exc
        return _project_data(project)

    @app.get("/api/projects")
    def list_projects(session: Session = Depends(get_session)):
        return [_project_data(project) for project in list_project_records(session)]

    @app.get("/api/projects/{project_id}")
    def project_detail(project_id: int, session: Session = Depends(get_session)):
        project = get_project(session, project_id)
        if project is None:
            raise HTTPException(404, "Projeto editorial não encontrado.")
        data = _project_data(project)
        data["rights"] = [{
            "source_id": item.source_id, "rights_status": item.rights_status,
            "commercial_allowed": item.commercial_allowed, "human_approved": item.human_approved,
            "reviewed_by": item.reviewed_by, "notes": item.notes,
        } for item in project.rights_records]
        latest = latest_quality_check(session, project.id)
        data["quality"] = (
            {"passed": latest.passed, "score": latest.score, "issues": latest.issues}
            if latest else None
        )
        return data

    @app.post("/api/projects/{project_id}/generate")
    def generate_project(
        project_id: int, request: Request, session: Session = Depends(get_session)
    ):
        project = get_project(session, project_id)
        if project is None:
            raise HTTPException(404, "Projeto editorial não encontrado.")
        job = ProductionJob(
            kind="chapter_generation", status="processing", progress=0,
            message="Geração de capítulos iniciada.",
            input_data={"project_id": project_id}, started_at=utcnow(),
        )
        session.add(job)
        session.commit()
        session.refresh(job)
        job_id = job.id
        started = monotonic()
        try:
            count = generate_chapters(session, project, request.app.state.content_provider)
        except ChapterGenerationError as exc:
            session.rollback()
            failed_job = session.get(ProductionJob, job_id)
            failed_project = get_project(session, project_id)
            if failed_job is not None:
                failed_job.status = "failed"
                failed_job.error_message = str(exc)
                failed_job.message = str(exc)
                failed_job.finished_at = utcnow()
                failed_job.duration_seconds = round(monotonic() - started, 3)
            if failed_project is not None:
                failed_project.status = "generation_failed"
                failed_project.approved_for_commercial = False
            session.commit()
            raise HTTPException(
                exc.status_code,
                detail={"message": str(exc), "job_id": job_id},
            ) from exc
        except Exception as exc:
            session.rollback()
            failed_job = session.get(ProductionJob, job_id)
            failed_project = get_project(session, project_id)
            message = f"Falha inesperada na geração de capítulos ({type(exc).__name__})."
            if failed_job is not None:
                failed_job.status = "failed"
                failed_job.error_message = message
                failed_job.message = message
                failed_job.finished_at = utcnow()
                failed_job.duration_seconds = round(monotonic() - started, 3)
            if failed_project is not None:
                failed_project.status = "generation_failed"
                failed_project.approved_for_commercial = False
            session.commit()
            raise HTTPException(
                500, detail={"message": message, "job_id": job_id}
            ) from exc
        job.status = "completed"
        job.progress = 100
        job.message = f"{count} capítulos gerados e persistidos."
        job.finished_at = utcnow()
        job.duration_seconds = round(monotonic() - started, 3)
        session.commit()
        session.refresh(project)
        return {"job_id": job_id, "generated_chapters": count, "project": _project_data(project)}

    @app.patch("/api/chapters/{chapter_id}")
    def update_chapter(chapter_id: int, payload: ChapterUpdate, session: Session = Depends(get_session)):
        chapter = get_chapter(session, chapter_id)
        if chapter is None:
            raise HTTPException(404, "Capítulo não encontrado.")
        changes = payload.model_dump(exclude_unset=True)
        if not changes:
            raise HTTPException(400, "Nenhum campo foi enviado.")
        if "tables" in changes:
            changes["tables"] = [table.model_dump() for table in payload.tables or []]
        for field, value in changes.items():
            setattr(chapter, field, value)
        chapter.project.approved_for_commercial = False
        chapter.project.status = "draft"
        session.commit()
        session.refresh(chapter)
        return _chapter_data(chapter)

    @app.put("/api/projects/{project_id}/rights/{source_id}")
    def update_rights(
        project_id: int, source_id: int, payload: RightsUpdate, session: Session = Depends(get_session)
    ):
        project = get_project(session, project_id)
        record = get_project_rights(session, project_id, source_id)
        if project is None or record is None:
            raise HTTPException(404, "Fonte ou projeto não encontrado.")
        if payload.commercial_allowed and (
            not payload.human_approved or payload.rights_status in {"unknown", "protected"}
        ):
            raise HTTPException(400, "Uso comercial exige aprovação humana e direitos compatíveis.")
        record.rights_status = payload.rights_status
        record.commercial_allowed = payload.commercial_allowed
        record.human_approved = payload.human_approved
        record.reviewed_by = payload.reviewed_by.strip()
        record.notes = payload.notes.strip()
        project.approved_for_commercial = False
        project.status = "draft"
        session.commit()
        return {"status": "updated"}

    @app.post("/api/projects/{project_id}/quality")
    def quality_check(project_id: int, session: Session = Depends(get_session)):
        project = get_project(session, project_id)
        if project is None:
            raise HTTPException(404, "Projeto editorial não encontrado.")
        result = inspect_project(session, project)
        check = QualityCheck(
            project_id=project_id, passed=result["passed"],
            score=result["score"], issues=result["issues"],
        )
        session.add(check)
        project.status = "quality_passed" if result["passed"] else "needs_revision"
        project.approved_for_commercial = False
        session.commit()
        return result

    @app.post("/api/projects/{project_id}/approve")
    def approve_project(
        project_id: int, payload: ApprovalRequest, session: Session = Depends(get_session)
    ):
        project = get_project(session, project_id)
        if project is None:
            raise HTTPException(404, "Projeto editorial não encontrado.")
        incomplete = _incomplete_chapters(project)
        if incomplete:
            raise HTTPException(
                409,
                detail={
                    "message": "Aprovação bloqueada: todos os capítulos precisam ter conteúdo.",
                    "incomplete_chapters": incomplete,
                },
            )
        latest = latest_quality_check(session, project_id)
        rights_ready = all(
            record.human_approved and record.commercial_allowed
            and record.rights_status not in {"unknown", "protected"}
            for record in project.rights_records
        )
        if project.status != "quality_passed" or latest is None or not latest.passed or not rights_ready:
            raise HTTPException(409, "Execute um controle de qualidade aprovado e libere os direitos antes da aprovação comercial.")
        project.approved_for_commercial = True
        project.status = "approved"
        session.commit()
        return {"status": "approved", "approved_by": payload.approved_by.strip()}

    @app.post("/api/projects/{project_id}/export", status_code=201)
    def export_project(
        project_id: int, payload: ExportRequest, request: Request, session: Session = Depends(get_session)
    ):
        project = get_project(session, project_id)
        if project is None:
            raise HTTPException(404, "Projeto editorial não encontrado.")
        incomplete = _incomplete_chapters(project)
        if incomplete:
            raise HTTPException(
                409,
                detail={
                    "message": "Exportação bloqueada: todos os capítulos precisam ter conteúdo.",
                    "incomplete_chapters": incomplete,
                },
            )
        if payload.commercial and not project.approved_for_commercial:
            raise HTTPException(409, "Exportação comercial bloqueada: aprovação humana e controle de qualidade são obrigatórios.")
        latest = latest_quality_check(session, project_id)
        if payload.commercial and (latest is None or not latest.passed):
            raise HTTPException(409, "Exportação comercial bloqueada: execute e aprove o controle de qualidade.")
        if payload.commercial and not all(
            record.human_approved and record.commercial_allowed
            and record.rights_status not in {"unknown", "protected"}
            for record in project.rights_records
        ):
            raise HTTPException(409, "Exportação comercial bloqueada: há fontes sem autorização confirmada.")
        sources = {
            source.id: source for source in session.scalars(
                select(Source).where(Source.id.in_(project.source_ids or []))
            )
        } if project.source_ids else {}
        output = generate_pdf(project, sources, request.app.state.export_dir, payload.template)
        validation = validate_pdf(output)
        if not validation["valid"] or not validation["has_text"]:
            raise HTTPException(500, "O PDF gerado falhou na validação automática.")
        product = Product(
            project_id=project_id, title=project.title, file_path=str(output),
            template=payload.template,
            status="ready_for_commercial" if payload.commercial else "draft",
        )
        project.status = "ready_for_commercial" if payload.commercial else "exported"
        session.add(product)
        session.commit()
        session.refresh(product)
        return {
            "id": product.id, "title": product.title, "status": product.status,
            "template": product.template, "pages": validation["pages"],
            "download_url": f"/api/products/{product.id}/download",
        }

    @app.get("/api/products")
    def list_products(session: Session = Depends(get_session)):
        products = []
        for product in list_product_records(session):
            project = get_project(session, product.project_id)
            products.append({
                "id": product.id, "project_id": product.project_id, "title": product.title,
                "template": product.template, "status": product.status,
                "content_complete": bool(project and not _incomplete_chapters(project)),
                "created_at": product.created_at.isoformat(),
                "download_url": f"/api/products/{product.id}/download",
            })
        return products

    @app.get("/api/products/{product_id}/download")
    def download_product(product_id: int, request: Request, session: Session = Depends(get_session)):
        product = get_product(session, product_id)
        if product is None:
            raise HTTPException(404, "Produto não encontrado.")
        project = get_project(session, product.project_id)
        if project is None or _incomplete_chapters(project):
            raise HTTPException(
                409,
                detail="Download bloqueado: o ebook tem capítulos sem conteúdo substancial. "
                       "O arquivo antigo foi preservado, mas não pode ser utilizado.",
            )
        path = Path(product.file_path).resolve()
        try:
            path.relative_to(request.app.state.export_dir)
        except ValueError as exc:
            raise HTTPException(403, "Caminho do produto inválido.") from exc
        if not path.is_file():
            raise HTTPException(404, "Arquivo PDF não encontrado.")
        return FileResponse(path, media_type="application/pdf", filename=f"{safe_output_name(product.title)}.pdf")

    @app.get("/api/reports/opportunities")
    def opportunities(session: Session = Depends(get_session)):
        return {
            "topics": opportunity_report(session),
            "repeated_concepts": repeated_concepts(session),
        }

    return app


app = create_app()
