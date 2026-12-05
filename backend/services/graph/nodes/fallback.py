from typing import Any

from services.graph.prompts import SAFE_FALLBACK_ANSWER
from services.graph.state import GraphState
from services.graph.utils.run_log import log_event


def fallback_node(state: GraphState) -> dict[str, Any]:
    """Entrega a resposta segura fixa, usada quando as três tentativas foram reprovadas, e registra o início dela na trilha."""
    log_event("node_started", node="fallback")
    return {"final_answer": SAFE_FALLBACK_ANSWER}
