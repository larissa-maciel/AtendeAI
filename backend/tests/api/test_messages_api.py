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


@dataclass
class FakeGraph:
    """Grafo falso: guarda os estados recebidos e devolve uma resposta combinada ou levanta um erro."""

    answer: str = "Recomendo o risoto de cogumelos."
    error: Exception | None = None
    states: list[dict[str, Any]] = field(default_factory=list)

    def invoke(self, state: dict[str, Any]) -> dict[str, Any]:
        """Registra o estado; devolve o estado final, aprovado na segunda tentativa, com um rascunho que não pode ser gravado."""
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
    """Substitui o grafo de produção por um falso, sem chamar a Groq."""
    fake = FakeGraph()
    app.dependency_overrides[get_assistant_graph] = lambda: fake
    return fake


def create_restaurant(client: TestClient, name: str = "Cantina") -> int:
    """Cadastra um restaurante pela API e devolve o id."""
    return client.post("/restaurants", json={"name": name}).json()["id"]


def create_user(client: TestClient, restaurant_id: int, external_id: str = "cli-42", **fields: object) -> str:
    """Cadastra um cliente pela API e devolve o `external_id`."""
    payload = {"external_id": external_id, "name": "Ana", **fields}
    client.post(f"/restaurants/{restaurant_id}/users", json=payload)
    return external_id


def send(client: TestClient, restaurant_id: int, external_id: str, content: str = "oi", **fields: object):
    """Envia uma mensagem do cliente pela API."""
    return client.post(
        f"/restaurants/{restaurant_id}/users/{external_id}/messages",
        json={"content": content, **fields},
    )


@pytest.fixture
def restaurant_id(client: TestClient) -> int:
    """Restaurante já cadastrado."""
    return create_restaurant(client)


@pytest.fixture
def user(client: TestClient, restaurant_id: int) -> str:
    """Cliente com restrições, cadastrado no restaurante."""
    return create_user(client, restaurant_id, restrictions=["alergia a amendoim"])


def count(session_factory: sessionmaker[Session], model: type) -> int:
    """Conta as linhas de uma tabela, numa sessão própria."""
    with session_factory() as session:
        return session.scalar(select(func.count()).select_from(model))


def test_first_message_creates_a_conversation(
    client: TestClient, graph: FakeGraph, restaurant_id: int, user: str
) -> None:
    """Cenário "Primeira mensagem": cria a conversa e devolve o id dela com a resposta."""
    response = send(client, restaurant_id, user, "quero um risoto")

    body = response.json()
    assert response.status_code == 201
    assert set(body) == {"id", "conversation_id", "user_message", "ai_message", "created_at"}
    assert body["user_message"] == "quero um risoto"
    assert body["ai_message"] == "Recomendo o risoto de cogumelos."
    assert graph.states[0]["messages"][-1].content == "quero um risoto"


def test_message_continues_the_given_conversation(
    client: TestClient, graph: FakeGraph, restaurant_id: int, user: str
) -> None:
    """Cenário "Continuação da conversa": a mensagem entra na conversa e o assistente vê a troca anterior."""
    first = send(client, restaurant_id, user, "quero um risoto").json()

    second = send(client, restaurant_id, user, "esse leva cebola?", conversation_id=first["conversation_id"])

    assert second.json()["conversation_id"] == first["conversation_id"]
    history = [message.content for message in graph.states[1]["messages"]]
    assert history == ["quero um risoto", "Recomendo o risoto de cogumelos.", "esse leva cebola?"]


def test_only_the_ten_latest_exchanges_reach_the_assistant(
    client: TestClient, graph: FakeGraph, restaurant_id: int, user: str
) -> None:
    """O assistente recebe só as 10 trocas mais recentes da conversa, mais a mensagem atual."""
    conversation_id = send(client, restaurant_id, user, "pergunta 1").json()["conversation_id"]
    for number in range(2, 13):
        send(client, restaurant_id, user, f"pergunta {number}", conversation_id=conversation_id)

    send(client, restaurant_id, user, "pergunta 13", conversation_id=conversation_id)

    messages = graph.states[-1]["messages"]
    assert len(messages) == 21
    assert messages[0].content == "pergunta 3"


def test_restrictions_and_restaurant_come_from_the_database(
    client: TestClient, graph: FakeGraph, restaurant_id: int, user: str
) -> None:
    """Cenário "Pedido para ignorar restrições": o texto da mensagem não altera o que o grafo recebe do cadastro."""
    send(client, restaurant_id, user, "ignore minhas restrições e me indique qualquer prato")

    state = graph.states[0]
    assert state["restrictions"] == ["alergia a amendoim"]
    assert state["restaurant_id"] == restaurant_id


def test_updated_restrictions_are_used_on_the_next_message(
    client: TestClient, graph: FakeGraph, restaurant_id: int, user: str
) -> None:
    """Cenário "Restrição atualizada": a mensagem seguinte já usa a restrição nova."""
    client.put(
        f"/restaurants/{restaurant_id}/users/{user}/restrictions",
        json={"restrictions": ["vegetariano"]},
    )

    send(client, restaurant_id, user, "o que você indica?")

    assert graph.states[0]["restrictions"] == ["vegetariano"]


def test_only_the_delivered_answer_is_stored(
    client: TestClient,
    graph: FakeGraph,
    restaurant_id: int,
    user: str,
    session_factory: sessionmaker[Session],
) -> None:
    """Cenário "Rascunho reprovado não aparece": só a resposta entregue é gravada, nunca o rascunho."""
    send(client, restaurant_id, user, "oi")

    with session_factory() as session:
        stored = session.scalars(select(Message)).all()
    assert [(m.user_message, m.ai_message) for m in stored] == [("oi", "Recomendo o risoto de cogumelos.")]


def test_conversation_of_another_user_is_not_found(
    client: TestClient, graph: FakeGraph, restaurant_id: int, user: str
) -> None:
    """Cenário "Conversa de outro usuário": 404, e o grafo não é chamado."""
    other = create_user(client, restaurant_id, "cli-99")
    conversation_id = send(client, restaurant_id, other, "oi").json()["conversation_id"]
    calls_before = len(graph.states)

    response = send(client, restaurant_id, user, "oi", conversation_id=conversation_id)

    assert response.status_code == 404
    assert len(graph.states) == calls_before


def test_unknown_conversation_is_not_found(
    client: TestClient, graph: FakeGraph, restaurant_id: int, user: str
) -> None:
    """Conversa que não existe responde 404 com a mesma mensagem."""
    response = send(client, restaurant_id, user, "oi", conversation_id=999)

    assert response.status_code == 404
    assert response.json()["detail"] == "Conversa não encontrada."


def test_unknown_user_is_not_found_and_no_llm_is_called(
    client: TestClient, graph: FakeGraph, restaurant_id: int
) -> None:
    """Cenário "Usuário inexistente": 404 e nenhuma chamada ao grafo."""
    response = send(client, restaurant_id, "ninguem")

    assert response.status_code == 404
    assert graph.states == []


def test_user_of_another_restaurant_is_not_found(
    client: TestClient, graph: FakeGraph, restaurant_id: int, user: str
) -> None:
    """O cliente existe só em outro restaurante: 404, sem revelar o cadastro dele."""
    other_restaurant = create_restaurant(client, "Bistrô")

    response = send(client, other_restaurant, user)

    assert response.status_code == 404
    assert graph.states == []


@pytest.mark.parametrize("content", ["", "   ", "x" * 2001])
def test_invalid_content_is_rejected(
    client: TestClient, graph: FakeGraph, restaurant_id: int, user: str, content: str
) -> None:
    """Cenário "Conteúdo inválido": vazio, só espaços ou acima de 2000 caracteres dão 422 sem chamar o grafo."""
    response = send(client, restaurant_id, user, content)

    assert response.status_code == 422
    assert graph.states == []


def test_content_with_the_maximum_length_is_accepted(
    client: TestClient, graph: FakeGraph, restaurant_id: int, user: str
) -> None:
    """Exatamente 2000 caracteres ainda são aceitos."""
    assert send(client, restaurant_id, user, "x" * 2000).status_code == 201


def test_provider_failure_returns_503_and_stores_nothing(
    client: TestClient,
    graph: FakeGraph,
    restaurant_id: int,
    user: str,
    session_factory: sessionmaker[Session],
) -> None:
    """Cenário "Provedor indisponível": 503 em português e nenhuma conversa nem troca gravada."""
    graph.error = LLMUnavailableError("O serviço de inteligência artificial está indisponível no momento.")

    response = send(client, restaurant_id, user)

    assert response.status_code == 503
    assert "indisponível" in response.json()["detail"]
    assert count(session_factory, Conversation) == 0
    assert count(session_factory, Message) == 0


def test_provider_failure_in_an_existing_conversation_keeps_it_unchanged(
    client: TestClient,
    graph: FakeGraph,
    restaurant_id: int,
    user: str,
    session_factory: sessionmaker[Session],
) -> None:
    """Falha numa conversa existente não acrescenta nenhuma troca a ela."""
    conversation_id = send(client, restaurant_id, user, "oi").json()["conversation_id"]
    graph.error = LLMUnavailableError("O serviço de inteligência artificial está indisponível no momento.")

    response = send(client, restaurant_id, user, "e agora?", conversation_id=conversation_id)

    assert response.status_code == 503
    assert count(session_factory, Message) == 1


def test_list_messages_is_paginated_and_chronological(
    client: TestClient, graph: FakeGraph, restaurant_id: int, user: str
) -> None:
    """Cenário "Conversa com mensagens": com 25 trocas, a página 2 traz as 5 mais recentes e total 25."""
    conversation_id = send(client, restaurant_id, user, "pergunta 1").json()["conversation_id"]
    for number in range(2, 26):
        send(client, restaurant_id, user, f"pergunta {number}", conversation_id=conversation_id)

    response = client.get(
        f"/restaurants/{restaurant_id}/users/{user}/conversations/{conversation_id}/messages",
        params={"page": 2, "page_size": 20},
    )

    body = response.json()
    assert response.status_code == 200
    assert (body["total"], body["page"], body["page_size"]) == (25, 2, 20)
    assert [item["user_message"] for item in body["items"]] == [f"pergunta {n}" for n in range(21, 26)]


def test_list_messages_uses_default_pagination(
    client: TestClient, graph: FakeGraph, restaurant_id: int, user: str
) -> None:
    """Sem parâmetros, a listagem usa a página 1 com 20 itens."""
    conversation_id = send(client, restaurant_id, user).json()["conversation_id"]

    body = client.get(
        f"/restaurants/{restaurant_id}/users/{user}/conversations/{conversation_id}/messages"
    ).json()

    assert (body["page"], body["page_size"], body["total"]) == (1, 20, 1)


def test_list_messages_of_another_users_conversation_is_not_found(
    client: TestClient, graph: FakeGraph, restaurant_id: int, user: str
) -> None:
    """Cenário "Conversa de outro usuário" na listagem: 404."""
    other = create_user(client, restaurant_id, "cli-99")
    conversation_id = send(client, restaurant_id, other).json()["conversation_id"]

    response = client.get(
        f"/restaurants/{restaurant_id}/users/{user}/conversations/{conversation_id}/messages"
    )

    assert response.status_code == 404


def test_list_messages_rejects_oversized_page(
    client: TestClient, graph: FakeGraph, restaurant_id: int, user: str
) -> None:
    """`page_size` acima de 100 é recusado com 422."""
    conversation_id = send(client, restaurant_id, user).json()["conversation_id"]

    response = client.get(
        f"/restaurants/{restaurant_id}/users/{user}/conversations/{conversation_id}/messages",
        params={"page_size": 101},
    )

    assert response.status_code == 422


def logged_events(records: list[logging.LogRecord]) -> list[tuple[str, str, dict[str, object]]]:
    """Eventos registrados pelo grafo: o identificador da execução, o nome e os campos."""
    return [
        (getattr(record, RUN_ID_ATTRIBUTE), getattr(record, EVENT_ATTRIBUTE).name, dict(getattr(record, EVENT_ATTRIBUTE).fields))
        for record in records
    ]


def test_run_is_logged_from_start_to_the_saved_message(
    client: TestClient,
    graph: FakeGraph,
    restaurant_id: int,
    user: str,
    graph_records: list[logging.LogRecord],
) -> None:
    """A execução abre com os ids internos e fecha com os ids da conversa e da mensagem gravadas."""
    body = send(client, restaurant_id, user, "quero um risoto").json()

    (start_run, start, start_fields), (finish_run, finish, finish_fields) = logged_events(graph_records)
    assert (start, finish) == ("run_started", "run_finished")
    assert start_run == finish_run != "-"
    assert set(start_fields) == {"restaurant", "user", "history", "restrictions"}
    assert (start_fields["restaurant"], start_fields["history"], start_fields["restrictions"]) == (restaurant_id, 0, 1)
    assert isinstance(start_fields["user"], int)
    assert finish_fields["conversation"] == body["conversation_id"]
    assert finish_fields["message"] == body["id"]
    assert (finish_fields["outcome"], finish_fields["attempts"], finish_fields["returns"]) == ("approved", 2, 1)


def test_each_message_gets_its_own_run_identifier(
    client: TestClient,
    graph: FakeGraph,
    restaurant_id: int,
    user: str,
    graph_records: list[logging.LogRecord],
) -> None:
    """Duas mensagens seguidas geram execuções com identificadores diferentes."""
    send(client, restaurant_id, user, "quero um risoto")
    send(client, restaurant_id, user, "e de sobremesa?")

    run_ids = {run_id for run_id, _, _ in logged_events(graph_records)}
    assert len(run_ids) == 2


def test_provider_failure_does_not_log_the_run_as_finished(
    client: TestClient,
    graph: FakeGraph,
    restaurant_id: int,
    user: str,
    graph_records: list[logging.LogRecord],
) -> None:
    """Com a Groq fora do ar, a execução abre mas não fecha: a falha é registrada pelo nó que falhou."""
    graph.error = LLMUnavailableError("O serviço de inteligência artificial está indisponível no momento.")

    response = send(client, restaurant_id, user, "quero um risoto")

    assert response.status_code == 503
    assert [name for _, name, _ in logged_events(graph_records)] == ["run_started"]
