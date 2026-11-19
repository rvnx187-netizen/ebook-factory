from pathlib import Path
import time
import pytest

from app.knowledge.classifier import classify_text, extract_keywords
from app.knowledge.providers import (
    EditorialPrompt, ProviderUnavailableError, UnconfiguredContentProvider,
)


def test_local_classification_and_keywords():
    text = "Banco de dados SQL: modelagem de tabela, consulta e análise de dados."
    topics = dict(classify_text(text))
    keywords = dict(extract_keywords(text))
    assert topics["Banco de dados"] > 0
    assert "banco" in keywords
    assert "dados" in keywords
    assert "de" not in keywords


def test_unconfigured_provider_does_not_simulate_generated_content():
    provider = UnconfiguredContentProvider()
    with pytest.raises(ProviderUnavailableError, match="Nenhum provedor de IA está configurado"):
        provider.generate(EditorialPrompt(
            topic="SQL", audience="iniciantes", difficulty="beginner",
            objective="consultar dados", chapter_title="Consultas",
            section="Consultas básicas",
        ))


def test_analysis_persists_topics_and_opportunities(client, tmp_path: Path):
    root = tmp_path / "library"
    root.mkdir()
    (root / "database.txt").write_text(
        "Banco de dados SQL, tabela, consultas, modelagem e análise de dados.",
        encoding="utf-8",
    )
    (root / "second-database.txt").write_text(
        "Banco de dados relacional: SQL, tabelas, modelagem e consultas.",
        encoding="utf-8",
    )
    job = client.post("/api/import", json={"directory": str(root)}).json()
    for _ in range(100):
        state = next(item for item in client.get("/api/jobs").json() if item["id"] == job["id"])
        if state["status"] in {"completed", "failed"}:
            break
        time.sleep(0.03)
    assert state["status"] == "completed"
    result = client.post("/api/knowledge/analyze").json()
    assert result["analyzed"] == 2
    assert any(item["topic"] == "Banco de dados" for item in result["opportunities"])
    assert any(item["concept"] == "dados" and item["source_count"] == 2
               for item in result["repeated_concepts"])
    topic = next(item for item in client.get("/api/topics").json() if item["name"] == "Banco de dados")
    assert topic["source_count"] == 2
