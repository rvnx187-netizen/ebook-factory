import time
from pathlib import Path

import pymupdf
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api import create_app
from app.models import Chapter, Product


def create_project(client, source_ids=None):
    return client.post("/api/projects", json={
        "title": "Guia fictício de dados",
        "audience": "estudantes iniciantes",
        "difficulty": "beginner",
        "learning_objective": "explicar conceitos básicos de dados",
        "main_topic": "Banco de dados",
        "source_ids": source_ids or [],
    })


def add_human_authored_chapters(client, project_id):
    project = client.get(f"/api/projects/{project_id}").json()
    expected = []
    for chapter in project["chapters"]:
        marker = f"CHAPTER-BODY-{chapter['position']:02d}"
        paragraph = (
            f"{marker}: Este parágrafo foi escrito manualmente como conteúdo fictício de teste. "
            "Ele demonstra a persistência do corpo editorial e sua presença no PDF. "
            "Nenhum texto de inteligência artificial é simulado neste teste."
        )
        response = client.patch(f"/api/chapters/{chapter['id']}", json={
            "content": paragraph,
            "provenance": "Parágrafo de autoria do fixture de teste; não é saída de IA.",
            "references": [f"Referência fictícia de teste do capítulo {chapter['position']}."],
        })
        assert response.status_code == 200
        expected.append(marker)
    return expected


def test_empty_provider_failure_is_logged_and_never_accepted(tmp_path: Path):
    class EmptyResponseProvider:
        name = "empty-test-provider"
        configured = True

        def generate(self, prompt):
            return ""

    application = create_app(
        f"sqlite:///{(tmp_path / 'empty-provider.db').as_posix()}",
        tmp_path / "exports",
        EmptyResponseProvider(),
    )
    with TestClient(application) as test_client:
        project_id = create_project(test_client).json()["id"]
        response = test_client.post(f"/api/projects/{project_id}/generate")
        assert response.status_code == 502
        assert "retornou conteúdo vazio" in response.json()["detail"]["message"]
        job_id = response.json()["detail"]["job_id"]
        job = next(item for item in test_client.get("/api/jobs").json() if item["id"] == job_id)
        assert job["status"] == "failed"
        assert job["error_message"]
        persisted = test_client.get(f"/api/projects/{project_id}").json()
        assert all(not chapter["content"] for chapter in persisted["chapters"])


def test_legacy_incomplete_product_is_blocked_but_preserved(client, tmp_path: Path):
    project_id = create_project(client).json()["id"]
    legacy_file = tmp_path / "exports" / "old-title-only.pdf"
    legacy_file.parent.mkdir(exist_ok=True)
    legacy_file.write_bytes(b"legacy artifact retained")
    with client.app.state.sessions() as session:
        product = Product(
            project_id=project_id, title="Legacy test product",
            file_path=str(legacy_file), template="midnight", status="draft",
        )
        session.add(product)
        session.commit()
        product_id = product.id

    entry = next(item for item in client.get("/api/products").json() if item["id"] == product_id)
    assert entry["content_complete"] is False
    response = client.get(entry["download_url"])
    assert response.status_code == 409
    assert legacy_file.read_bytes() == b"legacy artifact retained"


def test_four_chapters_persist_and_render_and_empty_export_is_blocked(client):
    created = create_project(client)
    assert created.status_code == 201
    project_id = created.json()["id"]
    assert len(created.json()["chapters"]) == 4
    assert all(not chapter["content"] for chapter in created.json()["chapters"])
    assert client.get("/api/providers/status").json() == {
        "name": "unconfigured", "configured": False,
    }

    generation = client.post(f"/api/projects/{project_id}/generate")
    assert generation.status_code == 503
    assert "Nenhum provedor de IA está configurado" in generation.json()["detail"]["message"]
    job_id = generation.json()["detail"]["job_id"]
    job = next(item for item in client.get("/api/jobs").json() if item["id"] == job_id)
    assert job["status"] == "failed"
    assert "provedor" in job["error_message"].casefold()
    assert all(not chapter["content"] for chapter in client.get(f"/api/projects/{project_id}").json()["chapters"])

    assert client.post(f"/api/projects/{project_id}/quality").json()["passed"] is False
    blocked = client.post(
        f"/api/projects/{project_id}/export",
        json={"template": "midnight", "commercial": False},
    )
    assert blocked.status_code == 409
    assert len(blocked.json()["detail"]["incomplete_chapters"]) == 4
    assert client.post(
        f"/api/projects/{project_id}/approve", json={"approved_by": "Revisora"}
    ).status_code == 409

    expected = add_human_authored_chapters(client, project_id)
    retrieved = client.get(f"/api/projects/{project_id}").json()["chapters"]
    assert len(retrieved) == 4
    assert all(chapter["content"] and chapter["provenance"] for chapter in retrieved)
    assert all(marker in chapter["content"] for marker, chapter in zip(expected, retrieved))
    with client.app.state.sessions() as session:
        persisted = session.scalars(
            select(Chapter).where(Chapter.project_id == project_id).order_by(Chapter.position)
        ).all()
        assert len(persisted) == 4
        assert all(chapter.content.strip() for chapter in persisted)
        assert all(marker in chapter.content for marker, chapter in zip(expected, persisted))

    quality = client.post(f"/api/projects/{project_id}/quality").json()
    assert quality["passed"] is True
    assert client.post(
        f"/api/projects/{project_id}/export",
        json={"template": "midnight", "commercial": True},
    ).status_code == 409

    approved = client.post(f"/api/projects/{project_id}/approve", json={"approved_by": "Revisora"})
    assert approved.status_code == 200
    commercial = client.post(
        f"/api/projects/{project_id}/export",
        json={"template": "sage", "commercial": True},
    )
    assert commercial.status_code == 201
    product = commercial.json()
    assert product["pages"] > 1
    downloaded = client.get(product["download_url"])
    assert downloaded.status_code == 200
    assert downloaded.content.startswith(b"%PDF")
    with pymupdf.open(stream=downloaded.content, filetype="pdf") as document:
        page_text = [page.get_text() for page in document]
    for chapter, marker in zip(retrieved, expected):
        matching_pages = [
            page for page in page_text
            if marker in page and chapter["title"] in page
        ]
        assert len(matching_pages) == 1
    assert all(marker in "\n".join(page_text) for marker in expected)

    review_copy = client.post(
        f"/api/projects/{project_id}/export",
        json={"template": "midnight", "commercial": False},
    )
    assert review_copy.status_code == 201
    assert review_copy.json()["status"] == "draft"


def test_commercial_export_requires_human_rights_review(client, tmp_path: Path):
    source_dir = tmp_path / "sources"
    source_dir.mkdir()
    (source_dir / "authorized-material.txt").write_text(
        "database SQL table query learning", encoding="utf-8"
    )
    started = client.post("/api/import", json={"directory": str(source_dir)}).json()
    for _ in range(100):
        jobs = client.get("/api/jobs").json()
        job = next(item for item in jobs if item["id"] == started["id"])
        if job["status"] in {"completed", "failed"}:
            break
        time.sleep(0.03)
    assert job["status"] == "completed"
    source = client.get("/api/sources").json()[0]
    project = create_project(client, [source["id"]]).json()
    project_id = project["id"]
    add_human_authored_chapters(client, project_id)
    assert client.post(f"/api/projects/{project_id}/quality").json()["passed"] is False

    unsafe = client.put(
        f"/api/projects/{project_id}/rights/{source['id']}",
        json={
            "rights_status": "unknown", "commercial_allowed": True,
            "human_approved": True, "reviewed_by": "Revisor", "notes": "",
        },
    )
    assert unsafe.status_code == 400
    allowed = client.put(
        f"/api/projects/{project_id}/rights/{source['id']}",
        json={
            "rights_status": "authorized", "commercial_allowed": True,
            "human_approved": True, "reviewed_by": "Revisor", "notes": "Autorização verificada.",
        },
    )
    assert allowed.status_code == 200
    assert client.post(f"/api/projects/{project_id}/quality").json()["passed"] is True
    assert client.post(f"/api/projects/{project_id}/approve", json={"approved_by": "Editora"}).status_code == 200


def test_chapter_edits_reset_commercial_approval(client):
    project_id = create_project(client).json()["id"]
    add_human_authored_chapters(client, project_id)
    assert client.post(f"/api/projects/{project_id}/quality").json()["passed"]
    assert client.post(f"/api/projects/{project_id}/approve", json={"approved_by": "Editor"}).status_code == 200
    chapter_id = client.get(f"/api/projects/{project_id}").json()["chapters"][0]["id"]
    saved = client.patch(f"/api/chapters/{chapter_id}", json={
        "content": "Revisão editorial manual incompleta.",
    })
    assert saved.status_code == 200
    assert client.get(f"/api/projects/{project_id}").json()["approved_for_commercial"] is False
    assert client.post(
        f"/api/projects/{project_id}/approve", json={"approved_by": "Editor"}
    ).status_code == 409
    assert client.post(
        f"/api/projects/{project_id}/export",
        json={"template": "midnight", "commercial": True},
    ).status_code == 409


def test_quality_reports_duplicate_titles_and_content(client):
    project_id = create_project(client).json()["id"]
    add_human_authored_chapters(client, project_id)
    chapters = client.get(f"/api/projects/{project_id}").json()["chapters"]
    updated = client.patch(
        f"/api/chapters/{chapters[1]['id']}",
        json={"title": chapters[0]["title"], "content": chapters[0]["content"]},
    )
    assert updated.status_code == 200
    report = client.post(f"/api/projects/{project_id}/quality").json()
    issue_codes = {item["code"] for item in report["issues"]}
    assert {"duplicate_title", "repeated_content"} <= issue_codes
    assert report["passed"] is False


def test_pdf_renders_user_supplied_code_and_table_content(client):
    project_id = create_project(client).json()["id"]
    add_human_authored_chapters(client, project_id)
    chapter_id = client.get(f"/api/projects/{project_id}").json()["chapters"][0]["id"]
    saved = client.patch(f"/api/chapters/{chapter_id}", json={
        "code_examples": ["print('demo')"],
        "tables": [{"title": "Tabela de demonstração", "rows": [["Conceito", "Valor"], ["Itens fictícios", "3"]]}],
    })
    assert saved.status_code == 200
    assert client.post(f"/api/projects/{project_id}/quality").json()["passed"]
    product = client.post(f"/api/projects/{project_id}/export", json={
        "template": "midnight", "commercial": False,
    }).json()
    response = client.get(product["download_url"])
    with pymupdf.open(stream=response.content, filetype="pdf") as document:
        text = "\n".join(page.get_text() for page in document)
    assert "print('demo')" in text
    assert "Itens fictícios" in text
