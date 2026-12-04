from typing import Literal

from langgraph.graph import END

from services.graph.limits import MAX_ATTEMPTS
from services.graph.state import GraphState


def route_after_validator(state: GraphState) -> Literal["assistant", "fallback", "__end__"]:
    """Decide o próximo passo a partir do `respect` do veredito do validador.

    Aprovado (`respect` verdadeiro), o grafo termina com a resposta entregue.
    Reprovado, volta ao assistente enquanto houver tentativas; esgotadas, vai
    para a resposta segura.
    """
    validation = state["validation"]
    if validation is not None and validation.respect:
        return END
    if state["attempt"] >= MAX_ATTEMPTS:
        return "fallback"
    return "assistant"
