import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def test_dashboard_combines_modules(tmp_path, monkeypatch):
    from integrada_app import main

    monkeypatch.setattr(main, "DB", tmp_path / "integrada.db")
    with TestClient(main.app) as client:
        assert client.post("/api/clients", json={"name": "Ana", "email": "ana@example.com"}).status_code == 201
        assert client.post("/api/products", json={"name": "Café", "sku": "CAF-1", "quantity": 8}).status_code == 201
        assert client.post("/api/transactions", json={"description": "Venda", "amount_cents": 5000, "kind": "income"}).status_code == 201
        data = client.get("/api/dashboard").json()
        assert data == {"clients": 1, "products": 1, "stock_units": 8, "balance_cents": 5000}
