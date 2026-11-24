from pathlib import Path
import sys

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def test_product_crud(tmp_path: Path, monkeypatch):
    from estoque_app import main

    monkeypatch.setattr(main, "DB", tmp_path / "estoque.db")
    with TestClient(main.app) as client:
        payload = {"name": "Caderno", "sku": "CAD-001", "quantity": 10, "minimum_quantity": 2}
        created = client.post("/api/products", json=payload)
        assert created.status_code == 201
        product_id = created.json()["id"]
        assert client.get("/api/products?search=CAD").json()[0]["sku"] == "CAD-001"
        assert client.put(f"/api/products/{product_id}", json={**payload, "quantity": 1}).status_code == 200
        assert client.delete(f"/api/products/{product_id}").status_code == 204


def test_product_validation_and_duplicate_sku(tmp_path: Path, monkeypatch):
    from estoque_app import main

    monkeypatch.setattr(main, "DB", tmp_path / "estoque.db")
    with TestClient(main.app) as client:
        assert client.post("/api/products", json={"name": "A", "sku": "X", "quantity": -1}).status_code == 422
        payload = {"name": "Caneta", "sku": "CAN-001"}
        assert client.post("/api/products", json=payload).status_code == 201
        assert client.post("/api/products", json=payload).status_code == 409
