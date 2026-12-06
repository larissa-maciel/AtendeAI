import io
import logging
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from groq import APIConnectionError
from langchain_core.runnables import Runnable, RunnableLambda
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from models import Message, User
from routes.dependencies import DbSession, get_assistant_graph
from services.graph.graph import build_graph
from services.graph.schemas import ValidationResult
from services.graph.utils.run_log import GRAPH_LOGGER_NAME
from services.graph.utils.run_trail import RunTrailFormatter
from services.ingestion.rag import DishIndexStore
from tests.api.widget_helpers import bearer, session_token
from tests.fakes import KeywordEmbeddings, ScriptedChatModel, ai_answer, ai_search, sign_customer_token

ANSWER = "Temos pudim de leite. Confirme os ingredientes com a equipe do restaurante."
MESSAGE = "o que tem de sobremesa?"


@pytest.fixture
def real_graph(app: FastAPI, tmp_path: Path) -> None:
    """Troca o grafo de produção pelo grafo real com modelos falsos, que não repetem os dados da cliente."""
    store = DishIndexStore(tmp_path / "indexes", KeywordEmbeddings())

    def build(db: DbSession) -> Runnable:
        """Monta o grafo real na sessão da requisição: uma busca, a resposta e a aprovação."""
        assistant = ScriptedChatModel(responses=[ai_search("pudim"), ai_answer(ANSWER)])
        validator = RunnableLambda(lambda messages: ValidationResult(respect=True))
        return build_graph(assistant, validator, store, db)

    app.dependency_overrides[get_assistant_graph] = build


@pytest.fixture
def trail_output() -> Iterator[io.StringIO]:
    """Captura a trilha montada pelo formatter, como ela sairia na saída do processo."""
    logger = logging.getLogger(GRAPH_LOGGER_NAME)
    output = io.StringIO()
    handler = logging.StreamHandler(output)
    handler.setFormatter(RunTrailFormatter())
    previous_level = logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    yield output
    logger.removeHandler(handler)
    logger.setLevel(previous_level)


def ana_session(widget_client: TestClient, cantina: dict) -> str:
    """Abre a sessão da Ana com o token do restaurante, que traz o nome, o `external_id` e a restrição dela."""
    token = sign_customer_token(cantina["widget_secret"], sub="cli-ana", name="Ana", restrictions=["sem lactose"])
    return session_token(widget_client, cantina["widget_key"], token)


def send(widget_client: TestClient, token: str):
    """Envia a mensagem da Ana pelo widget."""
    return widget_client.post("/widget/messages", json={"content": MESSAGE}, headers=bearer(token))


def internal_user_id(session_factory: sessionmaker[Session], external_id: str) -> int:
    """Id interno da cliente, lido do banco."""
    with session_factory() as session:
        return session.scalar(select(User.id).where(User.external_id == external_id))


def test_trail_never_contains_the_customer_identity_message_or_restrictions(
    widget_client: TestClient,
    cantina: dict,
    real_graph: None,
    trail_output: io.StringIO,
    session_factory: sessionmaker[Session],
) -> None:
    response = send(widget_client, ana_session(widget_client, cantina))

    trail = trail_output.getvalue()
    assert response.status_code == 201
    for forbidden in ("Ana", "cli-ana", "sem lactose", MESSAGE):
        assert forbidden not in trail
    opening = next(line for line in trail.splitlines() if "==> run started" in line)
    assert f"user {internal_user_id(session_factory, 'cli-ana')}," in opening
    assert "<== run finished  APPROVED on attempt 1, 0 returns" in trail


def test_failing_trail_formatter_does_not_change_the_answer(
    widget_client: TestClient,
    cantina: dict,
    real_graph: None,
    trail_output: io.StringIO,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken_render(self: RunTrailFormatter, record: logging.LogRecord) -> list[str]:
        """Simula uma falha ao montar qualquer linha da trilha."""
        raise RuntimeError("falha ao montar a linha")

    monkeypatch.setattr(RunTrailFormatter, "render", broken_render)

    response = send(widget_client, ana_session(widget_client, cantina))

    assert response.status_code == 201
    assert response.json()["ai_message"] == ANSWER
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Message)) == 1
    assert "!!! log line dropped (event run_finished)" in trail_output.getvalue()


def test_provider_failure_returns_503_and_the_trail_shows_where_it_failed(
    app: FastAPI,
    widget_client: TestClient,
    cantina: dict,
    trail_output: io.StringIO,
    session_factory: sessionmaker[Session],
    tmp_path: Path,
) -> None:
    store = DishIndexStore(tmp_path / "indexes", KeywordEmbeddings())

    def unreachable(messages: list) -> ValidationResult:
        """Simula a Groq fora do ar durante a validação."""
        raise APIConnectionError(request=httpx.Request("POST", "https://api.groq.com"))

    def build(db: DbSession) -> Runnable:
        """Monta o grafo real com um validador que não alcança a Groq."""
        return build_graph(ScriptedChatModel(responses=[ai_answer(ANSWER)]), RunnableLambda(unreachable), store, db)

    app.dependency_overrides[get_assistant_graph] = build

    response = send(widget_client, ana_session(widget_client, cantina))

    trail = trail_output.getvalue()
    assert response.status_code == 503
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Message)) == 0
    assert "!!! run failed  validator attempt 1: APIConnectionError" in trail
    assert "<== run finished" not in trail
