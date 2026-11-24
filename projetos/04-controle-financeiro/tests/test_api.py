import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def test_transactions_and_summary(tmp_path, monkeypatch):
    from financeiro_app import main

    monkeypatch.setattr(main, "DB", tmp_path / "financeiro.db")
    with TestClient(main.app) as client:
        assert client.post("/api/transactions", json={"description": "Venda", "amount_cents": 10000, "kind": "income", "occurred_on": "2026-12-01"}).status_code == 201
        assert client.post("/api/transactions", json={"description": "Taxa", "amount_cents": 2500, "kind": "expense", "occurred_on": "2026-12-01"}).status_code == 201
        assert client.get("/api/summary").json()["balance_cents"] == 7500
        assert client.post("/api/transactions", json={"description": "x", "amount_cents": -1, "kind": "income", "occurred_on": "2026-12-01"}).status_code == 422
