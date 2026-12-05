import time
from collections.abc import Callable
from typing import Any

from core.exceptions import LLMUnavailableError
from services.graph.agents import AssistantAgent
from services.graph.state import GraphState
from services.graph.utils.run_log import log_event, log_run_failed


def make_assistant_node(agent: AssistantAgent) -> Callable[[GraphState], dict[str, Any]]:
    """Cria o nó do assistente, que gera o rascunho da tentativa atual.

    O agente recebe só a conversa (histórico, pergunta e feedbacks anteriores),
    então as buscas da tentativa começam do zero. O nó devolve o rascunho e os
    pratos encontrados, que o estado acumula entre as tentativas.
    """

    def assistant_node(state: GraphState) -> dict[str, Any]:
        """Roda o assistente, registra a tentativa na trilha e guarda o rascunho e os pratos buscados no estado.

        `attempt` no estado conta as tentativas já validadas, então esta é a
        tentativa seguinte. A falha da Groq é registrada aqui, onde se sabe em
        qual agente e tentativa ela aconteceu, e segue para virar `503`.
        """
        attempt = state["attempt"] + 1
        log_event("node_started", node="assistant", attempt=attempt)
        started = time.perf_counter()
        try:
            turn = agent.respond(state["messages"], state["restaurant_id"], state["restrictions"])
        except LLMUnavailableError as error:
            log_run_failed("assistant", attempt, error)
            raise
        log_event(
            "node_finished",
            blocks=[turn.draft] if turn.draft else [],
            node="assistant",
            attempt=attempt,
            seconds=time.perf_counter() - started,
            searches=turn.searches,
            model_calls=turn.model_calls,
            empty_draft=not turn.draft,
        )
        return {"draft": turn.draft, "dishes": turn.dishes}

    return assistant_node
