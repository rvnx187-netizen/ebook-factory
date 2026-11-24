from pathlib import Path
import sys

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def test_crud_client(tmp_path: Path, monkeypatch):
    database = tmp_path / "clientes.db"
    monkeypatch.setenv("CLIENTES_DATABASE", str(database))

    from clientes_app import database as database_module
    from clientes_app.main import app

    database_module.DATABASE_PATH = database
    with TestClient(app) as client:
        payload = {"name": "Joana Teste", "email": "joana@example.com", "phone": "11999990000", "notes": "Teste"}
        response = client.post("/api/clients", json=payload)
        assert response.status_code == 201
        created = response.json()
        assert created["email"] == payload["email"]

        listed = client.get("/api/clients?search=Joana")
        assert listed.status_code == 200
        assert len(listed.json()) == 1

        updated = client.put(f"/api/clients/{created['id']}", json={**payload, "name": "Joana Atualizada"})
        assert updated.status_code == 200
        assert updated.json()["name"] == "Joana Atualizada"

        deleted = client.delete(f"/api/clients/{created['id']}")
        assert deleted.status_code == 204
        assert client.get(f"/api/clients/{created['id']}").status_code == 404


def test_validation_and_duplicate_email(tmp_path: Path, monkeypatch):
    database = tmp_path / "clientes.db"
    monkeypatch.setenv("CLIENTES_DATABASE", str(database))

    from clientes_app import database as database_module
    from clientes_app.main import app

    database_module.DATABASE_PATH = database
    with TestClient(app) as client:
        invalid = client.post("/api/clients", json={"name": "A", "email": "invalido"})
        assert invalid.status_code == 422

        payload = {"name": "Cliente Único", "email": "unico@example.com"}
        assert client.post("/api/clients", json=payload).status_code == 201
        duplicate = client.post("/api/clients", json=payload)
        assert duplicate.status_code == 409
