import logging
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
from services.graph.utils.run_log import EVENT_ATTRIBUTE, RUN_ID_ATTRIBUTE
from tests.api.widget_helpers import bearer, create_restaurant, session_token
from tests.fakes import sign_customer_token


@dataclass
class FakeGraph:
    """Grafo falso: guarda os estados recebidos e devolve uma resposta aprovada, ou levanta o erro combinado."""

    answer: str = "Recomendo o risoto de cogumelos."
    error: Exception | None = None
    states: list[dict[str, Any]] = field(default_factory=list)

    def invoke(self, state: dict[str, Any]) -> dict[str, Any]:
        """Registra o estado e devolve o estado final, aprovado na segunda tentativa, com um rascunho que não pode ser gravado."""
        self.states.append(state)
        if self.error is not None:
            raise self.error
        return {
            **state,
            "draft": "rascunho reprovado",
            "final_answer": self.answer,
            "validation": ValidationResult(respect=True),
            "attempt": 2,
        }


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


def test_only_the_ten_latest_exchanges_reach_the_assistant(
    widget_client: TestClient, cantina: dict, graph: FakeGraph
) -> None:
    """O assistente recebe só as 10 trocas mais recentes da conversa, mais a mensagem atual."""
    token = session_token(widget_client, cantina["widget_key"])
    conversation_id = send(widget_client, token, "pergunta 1").json()["conversation_id"]
    for number in range(2, 13):
        send(widget_client, token, f"pergunta {number}", conversation_id=conversation_id)

    send(widget_client, token, "pergunta 13", conversation_id=conversation_id)

    messages = graph.states[-1]["messages"]
    assert len(messages) == 21
    assert messages[0].content == "pergunta 3"


def test_restrictions_of_the_latest_token_are_used_on_the_next_message(
    widget_client: TestClient, cantina: dict, graph: FakeGraph
) -> None:
    """Cenário "Restrição atualizada": a mensagem seguinte já usa as restrições do token mais recente."""
    token = session_token(widget_client, cantina["widget_key"], sign_customer_token(cantina["widget_secret"]))
    session_token(widget_client, cantina["widget_key"], sign_customer_token(cantina["widget_secret"], restrictions=["vegetariano"]))

    send(widget_client, token, "o que você indica?")

    assert graph.states[0]["restrictions"] == ["vegetariano"]


def test_only_the_delivered_answer_is_stored(
    widget_client: TestClient, cantina: dict, graph: FakeGraph, session_factory: sessionmaker[Session]
) -> None:
    """Cenário "Rascunho reprovado não aparece": só a resposta entregue é gravada, nunca o rascunho."""
    send(widget_client, session_token(widget_client, cantina["widget_key"]), "oi")

    with session_factory() as session:
        stored = session.scalars(select(Message)).all()
    assert [(m.user_message, m.ai_message) for m in stored] == [("oi", "Recomendo o risoto de cogumelos.")]


def test_unknown_conversation_is_not_found(widget_client: TestClient, cantina: dict, graph: FakeGraph) -> None:
    """Conversa que não existe responde 404 com a mesma mensagem de uma conversa de outro cliente."""
    response = send(widget_client, session_token(widget_client, cantina["widget_key"]), "oi", conversation_id=999)

    assert response.status_code == 404
    assert response.json()["detail"] == "Conversa não encontrada."
    assert graph.states == []


@pytest.mark.parametrize("content", ["", "   ", "x" * 2001])
def test_invalid_content_is_rejected(widget_client: TestClient, cantina: dict, graph: FakeGraph, content: str) -> None:
    """Cenário "Conteúdo inválido": vazio, só espaços ou acima de 2000 caracteres dão 422 sem chamar o grafo."""
    response = send(widget_client, session_token(widget_client, cantina["widget_key"]), content)

    assert response.status_code == 422
    assert graph.states == []


def test_content_with_the_maximum_length_is_accepted(widget_client: TestClient, cantina: dict, graph: FakeGraph) -> None:
    """Exatamente 2000 caracteres ainda são aceitos."""
    assert send(widget_client, session_token(widget_client, cantina["widget_key"]), "x" * 2000).status_code == 201


def test_provider_failure_in_an_existing_conversation_keeps_it_unchanged(
    widget_client: TestClient, cantina: dict, graph: FakeGraph, session_factory: sessionmaker[Session]
) -> None:
    """Falha numa conversa existente não acrescenta nenhuma troca a ela."""
    token = session_token(widget_client, cantina["widget_key"])
    conversation_id = send(widget_client, token, "oi").json()["conversation_id"]
    graph.error = LLMUnavailableError("O serviço de inteligência artificial está indisponível no momento.")

    response = send(widget_client, token, "e agora?", conversation_id=conversation_id)

    assert response.status_code == 503
    assert "indisponível" in response.json()["detail"]
    assert count(session_factory, Message) == 1


def logged_events(records: list[logging.LogRecord]) -> list[tuple[str, str, dict[str, object]]]:
    """Eventos registrados pelo grafo: o identificador da execução, o nome e os campos."""
    return [
        (getattr(record, RUN_ID_ATTRIBUTE), getattr(record, EVENT_ATTRIBUTE).name, dict(getattr(record, EVENT_ATTRIBUTE).fields))
        for record in records
    ]


def test_run_is_logged_from_start_to_the_saved_message(
    widget_client: TestClient, cantina: dict, graph: FakeGraph, graph_records: list[logging.LogRecord]
) -> None:
    """A execução abre com os ids internos e fecha com os ids da conversa e da mensagem gravadas."""
    body = send(widget_client, session_token(widget_client, cantina["widget_key"]), "quero um risoto").json()

    (start_run, start, start_fields), (finish_run, finish, finish_fields) = logged_events(graph_records)
    assert (start, finish) == ("run_started", "run_finished")
    assert start_run == finish_run != "-"
    assert set(start_fields) == {"restaurant", "user", "history", "restrictions"}
    assert (start_fields["restaurant"], start_fields["history"], start_fields["restrictions"]) == (cantina["id"], 0, 0)
    assert isinstance(start_fields["user"], int)
    assert (finish_fields["conversation"], finish_fields["message"]) == (body["conversation_id"], body["id"])
    assert (finish_fields["outcome"], finish_fields["attempts"], finish_fields["returns"]) == ("approved", 2, 1)


def test_each_message_gets_its_own_run_identifier(
    widget_client: TestClient, cantina: dict, graph: FakeGraph, graph_records: list[logging.LogRecord]
) -> None:
    """Duas mensagens seguidas geram execuções com identificadores diferentes."""
    token = session_token(widget_client, cantina["widget_key"])
    send(widget_client, token, "quero um risoto")
    send(widget_client, token, "e de sobremesa?")

    assert len({run_id for run_id, _, _ in logged_events(graph_records)}) == 2


def test_provider_failure_does_not_log_the_run_as_finished(
    widget_client: TestClient, cantina: dict, graph: FakeGraph, graph_records: list[logging.LogRecord]
) -> None:
    """Com a Groq fora do ar, a execução abre mas não fecha: a falha é registrada pelo nó que falhou."""
    token = session_token(widget_client, cantina["widget_key"])
    graph.error = LLMUnavailableError("O serviço de inteligência artificial está indisponível no momento.")

    assert send(widget_client, token).status_code == 503
    assert [name for _, name, _ in logged_events(graph_records)] == ["run_started"]
