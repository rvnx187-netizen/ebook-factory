from pathlib import Path

from fastapi.testclient import TestClient

from app.api import create_app


def test_project_persists_across_application_restart(tmp_path: Path):
    database = tmp_path / "persistent.db"
    export_dir = tmp_path / "exports"
    first_app = create_app(f"sqlite:///{database.as_posix()}", export_dir)
    with TestClient(first_app) as first_client:
        created = first_client.post("/api/projects", json={
            "title": "Projeto persistente de teste",
            "audience": "leitores fictícios",
            "difficulty": "intermediate",
            "learning_objective": "manter os dados após reiniciar",
            "main_topic": "Persistência local",
        })
        assert created.status_code == 201
        project_id = created.json()["id"]

    second_app = create_app(f"sqlite:///{database.as_posix()}", export_dir)
    with TestClient(second_app) as second_client:
        saved = second_client.get(f"/api/projects/{project_id}")
        assert saved.status_code == 200
        assert saved.json()["title"] == "Projeto persistente de teste"
        assert len(saved.json()["chapters"]) == 4
