import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def test_create_and_prevent_conflict(tmp_path, monkeypatch):
    from agenda_app import main

    monkeypatch.setattr(main, "DB", tmp_path / "agenda.db")
    with TestClient(main.app) as client:
        payload = {"customer": "Ana", "service": "Corte", "starts_at": "2026-12-01T09:00", "notes": ""}
        assert client.post("/api/appointments", json=payload).status_code == 201
        assert client.post("/api/appointments", json=payload).status_code == 409
        assert client.delete("/api/appointments/1").status_code == 204
