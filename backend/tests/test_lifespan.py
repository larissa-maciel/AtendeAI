from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import index
from services.ingestion.rag import DishIndexStore
from tests.fakes import KeywordEmbeddings


def test_lifespan_loads_embeddings_once_and_builds_index_store(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Na subida, o modelo é carregado uma vez e o armazenamento de índices usa a pasta configurada."""
    loads: list[int] = []

    def fake_build_embeddings() -> KeywordEmbeddings:
        """Conta quantas vezes o modelo seria carregado, sem baixar nada."""
        loads.append(1)
        return KeywordEmbeddings()

    monkeypatch.setattr(index, "wait_for_db", lambda: None)
    monkeypatch.setattr(index, "build_embeddings", fake_build_embeddings)
    monkeypatch.setattr(index.settings, "indexes_dir", tmp_path / "indexes")

    with TestClient(index.app) as client:
        client.get("/openapi.json")
        client.get("/openapi.json")
        store = client.app.state.index_store

        assert isinstance(store, DishIndexStore)
        assert store.indexes_dir == tmp_path / "indexes"
        assert store.embeddings is client.app.state.embeddings

    assert loads == [1]


def test_health_is_only_reachable_after_lifespan_finishes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A API só aceita requisições depois de o banco ser preparado e o modelo ser carregado."""
    events: list[str] = []

    def fake_wait_for_db() -> None:
        """Registra o fim da preparação do banco."""
        events.append("db")

    def fake_build_embeddings() -> KeywordEmbeddings:
        """Registra o fim do carregamento do modelo."""
        events.append("model")
        return KeywordEmbeddings()

    monkeypatch.setattr(index, "wait_for_db", fake_wait_for_db)
    monkeypatch.setattr(index, "build_embeddings", fake_build_embeddings)
    monkeypatch.setattr(index.settings, "indexes_dir", tmp_path / "indexes")

    client = TestClient(index.app)
    assert events == []

    with client:
        assert events == ["db", "model"]
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
