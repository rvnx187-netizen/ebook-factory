from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api import create_app


@pytest.fixture
def client(tmp_path: Path):
    database = tmp_path / "test.db"
    application = create_app(f"sqlite:///{database.as_posix()}", tmp_path / "exports")
    with TestClient(application) as test_client:
        yield test_client
