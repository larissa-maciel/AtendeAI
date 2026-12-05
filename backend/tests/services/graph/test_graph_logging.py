import logging
from collections.abc import Sequence
from typing import Any

import httpx
import pytest
from groq import APIConnectionError, RateLimitError
from langchain_core.exceptions import OutputParserException
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatResult
from langchain_core.runnables import RunnableLambda

from core.exceptions import LLMUnavailableError
from services.graph.graph import build_graph
from services.graph.schemas import ValidationResult
from services.graph.state import build_initial_state
from services.graph.utils.run_log import EVENT_ATTRIBUTE, RUN_ID_ATTRIBUTE, GraphEvent, graph_run, log_run_finished
from tests.fakes import ScriptedChatModel, ai_answer, ai_search
from tests.services.graph.conftest import MenuEnvironment
from tests.services.graph.test_graph import APPROVED, REJECTED, run_graph


def graph_events(records: list[logging.LogRecord]) -> list[GraphEvent]:
    """Eventos estruturados dos registros do grafo, na ordem."""
    return [getattr(record, EVENT_ATTRIBUTE) for record in records]


def named(events: list[GraphEvent], name: str) -> list[GraphEvent]:
    """Só os eventos com o nome informado."""
    return [event for event in events if event.name == name]


def test_assistant_attempt_logs_start_draft_and_counts(
    menu_env: MenuEnvironment, graph_records: list[logging.LogRecord]
) -> None:
    run_graph(menu_env, [ai_search("risoto"), ai_answer("Recomendo o risoto de cogumelos.")], [APPROVED])

    events = graph_events(graph_records)
    assert events[0] == GraphEvent("node_started", {"node": "assistant", "attempt": 1})
    (finished,) = named(events, "node_finished")
    assert finished.blocks == ("Recomendo o risoto de cogumelos.",)
    assert finished.fields["attempt"] == 1
    assert finished.fields["searches"] == 1
    assert finished.fields["model_calls"] == 2
    assert finished.fields["empty_draft"] is False
    assert finished.fields["seconds"] >= 0


def test_rejection_and_approval_are_logged_with_violations_and_feedback(
    menu_env: MenuEnvironment, graph_records: list[logging.LogRecord]
) -> None:
    run_graph(
        menu_env,
        [ai_search("lasanha"), ai_answer("Recomendo a lasanha."), ai_answer("Recomendo o risoto.")],
        [REJECTED, APPROVED],
    )

    events = graph_events(graph_records)
    assert GraphEvent("node_started", {"node": "validator", "attempt": 1}) in events
    rejected, approved = named(events, "verdict")
    assert (rejected.fields["attempt"], rejected.fields["decision"], rejected.fields["violations"]) == (1, "rejected", 1)
    assert rejected.blocks == ("violation: Lasanha: queijo parmesão", "feedback: Recomende outro prato.")
    assert (approved.fields["attempt"], approved.fields["decision"], approved.fields["violations"]) == (2, "approved", 0)
    assert approved.blocks == ()


def test_malformed_validator_output_is_logged_as_inconclusive(
    menu_env: MenuEnvironment, graph_records: list[logging.LogRecord]
) -> None:
    def malformed(messages: list) -> ValidationResult:
        """Simula o modelo do validador devolvendo algo fora do formato."""
        raise OutputParserException("saída inválida")

    assistant = ScriptedChatModel(responses=[ai_answer("Recomendo o risoto.")] * 3)
    graph = build_graph(assistant, RunnableLambda(malformed), menu_env.store, menu_env.db)
    graph.invoke(build_initial_state(menu_env.first, [], [], "quero um risoto"))

    decisions = [event.fields["decision"] for event in named(graph_events(graph_records), "verdict")]
    assert decisions == ["inconclusive", "inconclusive", "inconclusive"]


def test_empty_draft_is_rejected_without_calling_the_validator(
    menu_env: MenuEnvironment, graph_records: list[logging.LogRecord]
) -> None:
    _, _, validator_inputs = run_graph(menu_env, [ai_answer(""), ai_answer("Recomendo o risoto.")], [APPROVED])

    events = graph_events(graph_records)
    empty_draft = named(events, "node_finished")[0]
    assert empty_draft.blocks == ()
    assert empty_draft.fields["empty_draft"] is True
    first_verdict = named(events, "verdict")[0]
    assert (first_verdict.fields["decision"], first_verdict.fields["empty_draft"]) == ("rejected", True)
    assert len(validator_inputs) == 1


def test_approval_on_the_first_attempt_logs_no_route(
    menu_env: MenuEnvironment, graph_records: list[logging.LogRecord]
) -> None:
    run_graph(menu_env, [ai_answer("Recomendo o risoto.")], [APPROVED])

    assert named(graph_events(graph_records), "route") == []


def test_rejection_then_approval_logs_one_return(
    menu_env: MenuEnvironment, graph_records: list[logging.LogRecord]
) -> None:
    run_graph(menu_env, [ai_answer("Recomendo a lasanha."), ai_answer("Recomendo o risoto.")], [REJECTED, APPROVED])

    assert named(graph_events(graph_records), "route") == [GraphEvent("route", {"to": "assistant", "returns": 1})]


def test_three_rejections_log_two_returns_and_the_safe_answer(
    menu_env: MenuEnvironment, graph_records: list[logging.LogRecord]
) -> None:
    final, _, _ = run_graph(menu_env, [ai_answer("Recomendo a lasanha.")] * 3, [REJECTED] * 3)
    log_run_finished(final, 1.0, conversation_id=5, message_id=9)

    events = graph_events(graph_records)
    assert named(events, "route") == [
        GraphEvent("route", {"to": "assistant", "returns": 1}),
        GraphEvent("route", {"to": "assistant", "returns": 2}),
        GraphEvent("route", {"to": "fallback", "returns": 2}),
    ]
    assert events[-2] == GraphEvent("node_started", {"node": "fallback"})
    (finished,) = named(events, "run_finished")
    assert (finished.fields["outcome"], finished.fields["attempts"], finished.fields["returns"]) == ("fallback", 3, 2)


def test_parallel_searches_carry_the_run_identifier(
    menu_env: MenuEnvironment, graph_records: list[logging.LogRecord]
) -> None:
    three_searches = AIMessage(
        content="",
        tool_calls=[
            {"name": "search_menu", "args": {"query": query}, "id": f"call-{index}"}
            for index, query in enumerate(["risoto", "lasanha", "pudim"])
        ],
    )

    with graph_run(restaurant_id=menu_env.first, user_id=1) as run:
        run_graph(menu_env, [three_searches, ai_answer("Recomendo o risoto.")], [APPROVED])

    searches = [record for record in graph_records if record.msg == "search"]
    assert len(searches) == 3
    assert {getattr(record, RUN_ID_ATTRIBUTE) for record in searches} == {run.run_id}
    assert {getattr(record, RUN_ID_ATTRIBUTE) for record in graph_records} == {run.run_id}


class FailingChatModel(BaseChatModel):
    """Modelo de chat falso que sempre falha como a Groq fora do ar."""

    @property
    def _llm_type(self) -> str:
        """Identifica o modelo falso."""
        return "failing"

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> "FailingChatModel":
        """Devolve o próprio modelo, que continua falhando com as tools ligadas."""
        return self

    def _generate(self, messages: list[BaseMessage], stop: list[str] | None = None, run_manager: Any = None, **kwargs: Any) -> ChatResult:
        """Falha com erro de conexão da Groq."""
        raise APIConnectionError(request=httpx.Request("POST", "https://api.groq.com"))


def failure_events(records: list[logging.LogRecord]) -> list[logging.LogRecord]:
    """Registros de falha da execução."""
    return [record for record in records if record.msg == "run_failed"]


def test_assistant_failure_is_logged_with_the_error_type(
    menu_env: MenuEnvironment, graph_records: list[logging.LogRecord]
) -> None:
    graph = build_graph(FailingChatModel(), RunnableLambda(lambda messages: APPROVED), menu_env.store, menu_env.db)

    with pytest.raises(LLMUnavailableError):
        graph.invoke(build_initial_state(menu_env.first, [], [], "quero um risoto"))

    (failure,) = failure_events(graph_records)
    assert failure.levelno == logging.ERROR
    assert getattr(failure, EVENT_ATTRIBUTE).fields == {
        "node": "assistant",
        "attempt": 1,
        "error": "APIConnectionError",
        "status": None,
    }


def test_validator_failure_is_logged_without_the_provider_message(
    menu_env: MenuEnvironment, graph_records: list[logging.LogRecord]
) -> None:
    def rate_limited(messages: list) -> ValidationResult:
        """Simula a Groq recusando a chamada por limite de uso."""
        response = httpx.Response(429, request=httpx.Request("POST", "https://api.groq.com"))
        raise RateLimitError("Rate limit reached in organization org_secret123", response=response, body=None)

    assistant = ScriptedChatModel(responses=[ai_answer("Recomendo o risoto.")])
    graph = build_graph(assistant, RunnableLambda(rate_limited), menu_env.store, menu_env.db)

    with pytest.raises(LLMUnavailableError):
        graph.invoke(build_initial_state(menu_env.first, [], [], "quero um risoto"))

    (failure,) = failure_events(graph_records)
    event = getattr(failure, EVENT_ATTRIBUTE)
    assert event.fields == {"node": "validator", "attempt": 1, "error": "RateLimitError", "status": 429}
    assert "org_secret123" not in repr(event)
    assert named(graph_events(graph_records), "verdict") == []
