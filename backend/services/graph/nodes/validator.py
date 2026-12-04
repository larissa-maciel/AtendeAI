from collections.abc import Callable
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage

from services.graph.agents import ValidatorAgent
from services.graph.limits import MAX_ATTEMPTS
from services.graph.prompts import render_feedback_message
from services.graph.schemas import ValidationResult
from services.graph.state import GraphState

EMPTY_DRAFT_FEEDBACK = "A resposta veio vazia. Escreva uma resposta ao cliente."


def make_validator_node(agent: ValidatorAgent) -> Callable[[GraphState], dict[str, Any]]:
    """Cria o nó do validador, que aprova o rascunho ou o devolve ao assistente com feedback.

    O veredito é normalizado antes de ser guardado em `validation`: um
    `respect` verdadeiro que ainda lista violações vira falso, o lado seguro.
    A aresta condicional do grafo lê esse `respect`. Reprovada, o rascunho e o
    feedback entram na conversa do estado, para o assistente corrigir na
    próxima tentativa; eles existem só nesta execução e nunca são gravados
    nem devolvidos ao cliente.
    """

    def validator_node(state: GraphState) -> dict[str, Any]:
        """Valida o rascunho atual e atualiza a contagem de tentativas."""
        draft = state["draft"]
        attempt = state["attempt"] + 1
        if draft:
            result = agent.validate(draft, state["restrictions"], state["dishes"])
        else:
            result = ValidationResult(respect=False, feedback=EMPTY_DRAFT_FEEDBACK, violations=[])
        if result.violations and result.respect:
            result = result.model_copy(update={"respect": False})
        if result.respect:
            return {"validation": result, "attempt": attempt, "final_answer": draft}
        update: dict[str, Any] = {"validation": result, "attempt": attempt}
        if attempt < MAX_ATTEMPTS:
            correction: list = [
                HumanMessage(content=render_feedback_message(result.feedback, result.violations))
            ]
            if draft:
                correction.insert(0, AIMessage(content=draft))
            update["messages"] = correction
        return update

    return validator_node
