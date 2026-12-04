from typing import Any

from services.graph.prompts import SAFE_FALLBACK_ANSWER
from services.graph.state import GraphState


def fallback_node(state: GraphState) -> dict[str, Any]:
    """Entrega a resposta segura fixa, usada quando as três tentativas foram reprovadas."""
    return {"final_answer": SAFE_FALLBACK_ANSWER}
