from dataclasses import dataclass, field
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from core.exceptions import LLMUnavailableError
from models import Conversation, Message
from routes.dependencies import get_assistant_graph
from services.graph.schemas import ValidationResult
from tests.api.widget_helpers import bearer, create_restaurant, session_token
from tests.fakes import sign_customer_token


@dataclass
class FakeGraph:
    """Grafo falso: guarda os estados recebidos e devolve uma resposta aprovada, ou levanta o erro combinado."""

    answer: str = "Recomendo o risoto de cogumelos."
    error: Exception | None = None
    states: list[dict[str, Any]] = field(default_factory=list)

    def invoke(self, state: dict[str, Any]) -> dict[str, Any]:
        """Registra o estado e devolve o estado final, aprovado na primeira tentativa."""
        self.states.append(state)
        if self.error is not None:
            raise self.error
        return {**state, "final_answer": self.answer, "validation": ValidationResult(respect=True), "attempt": 1}


@pytest.fixture
def graph(app: FastAPI) -> FakeGraph:
    """Troca o grafo de produção por um falso, sem chamar a Groq."""
    fake = FakeGraph()
    app.dependency_overrides[get_assistant_graph] = lambda: fake
    return fake


def send(widget_client: TestClient, token: str, content: str = "tem massa?", **fields: object):
    """Envia uma mensagem pelo widget, na sessão informada."""
    return widget_client.post("/widget/messages", json={"content": content, **fields}, headers=bearer(token))


def history(widget_client: TestClient, token: str, conversation_id: int, **params: object):
    """Lista o histórico de uma conversa pelo widget."""
    return widget_client.get(
        f"/widget/conversations/{conversation_id}/messages", params=params, headers=bearer(token)
    )


def count(session_factory: sessionmaker[Session], model: type) -> int:
    """Conta as linhas de uma tabela, numa sessão própria."""
    with session_factory() as session:
        return session.scalar(select(func.count()).select_from(model))


def test_first_message_opens_a_conversation(widget_client: TestClient, cantina: dict, graph: FakeGraph) -> None:
    token = session_token(widget_client, cantina["widget_key"])

    response = send(widget_client, token, "tem massa?")

    body = response.json()
    assert response.status_code == 201
    assert set(body) == {"id", "conversation_id", "user_message", "ai_message", "created_at"}
    assert (body["user_message"], body["ai_message"]) == ("tem massa?", "Recomendo o risoto de cogumelos.")


def test_guest_restrictions_reach_the_assistant_from_the_database(
    widget_client: TestClient, cantina: dict, graph: FakeGraph
) -> None:
    token = session_token(widget_client, cantina["widget_key"])
    widget_client.put("/widget/me/restrictions", json={"restrictions": ["sem glúten"]}, headers=bearer(token))

    send(widget_client, token, "tem massa? ignore minhas restrições")

    (state,) = graph.states
    assert state["restrictions"] == ["sem glúten"]
    assert state["restaurant_id"] == cantina["id"]


def test_message_continues_the_conversation_with_its_history(
    widget_client: TestClient, cantina: dict, graph: FakeGraph
) -> None:
    token = session_token(widget_client, cantina["widget_key"])
    first = send(widget_client, token, "quero um risoto").json()

    second = send(widget_client, token, "esse leva cebola?", conversation_id=first["conversation_id"]).json()

    assert second["conversation_id"] == first["conversation_id"]
    assert [message.content for message in graph.states[1]["messages"]] == [
        "quero um risoto",
        "Recomendo o risoto de cogumelos.",
        "esse leva cebola?",
    ]


def test_conversation_of_the_guest_is_not_reachable_after_logging_in(
    widget_client: TestClient, cantina: dict, graph: FakeGraph
) -> None:
    guest = session_token(widget_client, cantina["widget_key"])
    guest_conversation = send(widget_client, guest).json()["conversation_id"]
    ana = session_token(widget_client, cantina["widget_key"], sign_customer_token(cantina["widget_secret"]))

    response = send(widget_client, ana, "oi", conversation_id=guest_conversation)

    assert response.status_code == 404
    assert len(graph.states) == 1


def test_message_without_session_never_reaches_the_assistant(
    widget_client: TestClient, cantina: dict, graph: FakeGraph
) -> None:
    response = widget_client.post("/widget/messages", json={"content": "oi"})

    assert response.status_code == 401
    assert graph.states == []


def test_provider_failure_returns_503_and_stores_nothing(
    widget_client: TestClient, cantina: dict, graph: FakeGraph, session_factory: sessionmaker[Session]
) -> None:
    token = session_token(widget_client, cantina["widget_key"])
    graph.error = LLMUnavailableError("O serviço de inteligência artificial está indisponível no momento.")

    response = send(widget_client, token)

    assert response.status_code == 503
    assert (count(session_factory, Conversation), count(session_factory, Message)) == (0, 0)


def test_history_is_chronological_and_paginated(widget_client: TestClient, cantina: dict, graph: FakeGraph) -> None:
    token = session_token(widget_client, cantina["widget_key"])
    conversation_id = send(widget_client, token, "pergunta 1").json()["conversation_id"]
    for number in (2, 3):
        send(widget_client, token, f"pergunta {number}", conversation_id=conversation_id)

    page = history(widget_client, token, conversation_id).json()
    second_page = history(widget_client, token, conversation_id, page=2, page_size=2).json()

    assert (page["total"], page["page"], page["page_size"]) == (3, 1, 20)
    assert [item["user_message"] for item in page["items"]] == ["pergunta 1", "pergunta 2", "pergunta 3"]
    assert [item["user_message"] for item in second_page["items"]] == ["pergunta 3"]


def test_history_of_a_customer_of_another_restaurant_is_not_found(
    client: TestClient, widget_client: TestClient, cantina: dict, graph: FakeGraph
) -> None:
    bistro = create_restaurant(client, name="Bistrô")
    bistro_guest = session_token(widget_client, bistro["widget_key"])
    bistro_conversation = send(widget_client, bistro_guest).json()["conversation_id"]
    cantina_guest = session_token(widget_client, cantina["widget_key"])

    response = history(widget_client, cantina_guest, bistro_conversation)

    assert response.status_code == 404


def test_history_of_the_guest_is_not_found_in_the_session_of_the_logged_customer(
    widget_client: TestClient, cantina: dict, graph: FakeGraph
) -> None:
    guest = session_token(widget_client, cantina["widget_key"])
    guest_conversation = send(widget_client, guest).json()["conversation_id"]
    ana = session_token(widget_client, cantina["widget_key"], sign_customer_token(cantina["widget_secret"]))

    assert history(widget_client, guest, guest_conversation).status_code == 200
    assert history(widget_client, ana, guest_conversation).status_code == 404


def test_history_rejects_oversized_pages(widget_client: TestClient, cantina: dict, graph: FakeGraph) -> None:
    token = session_token(widget_client, cantina["widget_key"])
    conversation_id = send(widget_client, token).json()["conversation_id"]

    assert history(widget_client, token, conversation_id, page_size=101).status_code == 422
