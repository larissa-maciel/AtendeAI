from collections.abc import Callable
from typing import Any

from services.graph.agents import AssistantAgent
from services.graph.state import GraphState


def make_assistant_node(agent: AssistantAgent) -> Callable[[GraphState], dict[str, Any]]:
    """Cria o nó do assistente, que gera o rascunho da tentativa atual.

    O agente recebe só a conversa (histórico, pergunta e feedbacks anteriores),
    então as buscas da tentativa começam do zero. O nó devolve o rascunho e os
    pratos encontrados, que o estado acumula entre as tentativas.
    """

    def assistant_node(state: GraphState) -> dict[str, Any]:
        """Roda o assistente e guarda o rascunho e os pratos buscados no estado."""
        turn = agent.respond(state["messages"], state["restaurant_id"], state["restrictions"])
        return {"draft": turn.draft, "dishes": turn.dishes}

    return assistant_node
