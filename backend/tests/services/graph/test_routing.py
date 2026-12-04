import pytest
from langgraph.graph import END

from services.graph.nodes import route_after_validator
from services.graph.schemas import ValidationResult
from services.graph.state import build_initial_state


def routed(respect: bool | None, attempt: int) -> str:
    """Devolve o próximo passo do grafo para um veredito (ou nenhum) e uma contagem de tentativas."""
    state = build_initial_state(1, [], [], "oi")
    state["attempt"] = attempt
    state["validation"] = None if respect is None else ValidationResult(respect=respect)
    return route_after_validator(state)


@pytest.mark.parametrize("attempt", [1, 2, 3])
def test_approved_verdict_ends_the_graph(attempt: int) -> None:
    """`respect` verdadeiro encerra o grafo, em qualquer tentativa."""
    assert routed(True, attempt) == END


@pytest.mark.parametrize("attempt", [1, 2])
def test_rejected_verdict_goes_back_to_the_assistant_while_attempts_remain(attempt: int) -> None:
    """`respect` falso volta ao assistente enquanto restam tentativas."""
    assert routed(False, attempt) == "assistant"


def test_rejected_verdict_goes_to_fallback_when_attempts_are_exhausted() -> None:
    """`respect` falso na terceira tentativa leva à resposta segura."""
    assert routed(False, 3) == "fallback"


def test_missing_verdict_is_never_treated_as_approved() -> None:
    """Sem veredito no estado, o grafo não termina: volta ao assistente ou vai ao fallback."""
    assert routed(None, 1) == "assistant"
    assert routed(None, 3) == "fallback"
