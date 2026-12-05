from typing import Literal

from langgraph.graph import END

from services.graph.limits import MAX_ATTEMPTS
from services.graph.state import GraphState
from services.graph.utils.run_log import log_event


def route_after_validator(state: GraphState) -> Literal["assistant", "fallback", "__end__"]:
    """Decide o próximo passo a partir do `respect` do veredito do validador.

    Aprovado (`respect` verdadeiro), o grafo termina com a resposta entregue.
    Reprovado, volta ao assistente enquanto houver tentativas; esgotadas, vai
    para a resposta segura.

    Só a reprovação é registrada na trilha: a volta ao assistente com o número
    daquele retorno (igual ao número da tentativa validada), ou a ida para a
    resposta segura com o total de retornos. A entrega já aparece no veredito
    aprovado e no fechamento da execução.
    """
    validation = state["validation"]
    if validation is not None and validation.respect:
        return END
    if state["attempt"] >= MAX_ATTEMPTS:
        log_event("route", to="fallback", returns=state["attempt"] - 1)
        return "fallback"
    log_event("route", to="assistant", returns=state["attempt"])
    return "assistant"
