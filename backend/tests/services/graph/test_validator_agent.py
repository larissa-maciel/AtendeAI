from decimal import Decimal

import httpx
import pytest
from groq import APIConnectionError
from langchain_core.exceptions import OutputParserException
from langchain_core.runnables import RunnableLambda

from core.exceptions import LLMUnavailableError
from schemas import DishResponse
from services.graph.agents import ValidatorAgent, Verdict
from services.graph.agents.validator import UNCONCLUSIVE_FEEDBACK
from services.graph.schemas import ValidationResult

DISH = DishResponse(
    id=1,
    position=0,
    name="Lasanha",
    description=None,
    ingredients=["massa", "queijo parmesão"],
    price=Decimal("40.00"),
    category=None,
)


def test_validator_sends_restrictions_dishes_and_draft_to_the_model() -> None:
    """O modelo recebe o prompt do validador e uma mensagem com restrições, pratos e rascunho."""
    received: list = []

    def fake(messages: list) -> ValidationResult:
        """Guarda as mensagens recebidas e aprova."""
        received.extend(messages)
        return ValidationResult(respect=True)

    ValidatorAgent(RunnableLambda(fake)).validate("Recomendo a lasanha.", ["sem lactose"], [DISH])

    system, human = received
    assert "revisor de segurança alimentar" in system.content
    assert "- sem lactose" in human.content
    assert "queijo parmesão" in human.content
    assert "Recomendo a lasanha." in human.content


def test_verdict_from_the_model_is_returned_as_is() -> None:
    """O veredito do modelo, com feedback e violações, chega ao chamador sem alteração."""
    verdict = ValidationResult(
        respect=False,
        feedback="Troque a lasanha.",
        violations=["Lasanha: queijo parmesão contém lactose"],
    )

    result = ValidatorAgent(RunnableLambda(lambda messages: verdict)).validate("x", [], [])

    assert result == Verdict(verdict, conclusive=True)


def test_malformed_output_rejects_the_draft() -> None:
    """Saída fora do formato reprova o rascunho: resposta não validada nunca é aprovada."""

    def malformed(messages: list) -> ValidationResult:
        """Simula o modelo devolvendo algo fora do schema."""
        raise OutputParserException("saída inválida")

    result = ValidatorAgent(RunnableLambda(malformed)).validate("x", [], [])

    assert result.result.respect is False
    assert result.result.feedback == UNCONCLUSIVE_FEEDBACK
    assert result.conclusive is False


def test_empty_output_rejects_the_draft() -> None:
    """Resposta vazia do modelo também reprova o rascunho."""
    result = ValidatorAgent(RunnableLambda(lambda messages: None)).validate("x", [], [])

    assert result.result.respect is False
    assert result.conclusive is False


def test_provider_failure_becomes_llm_unavailable() -> None:
    """Falha da Groq vira LLMUnavailableError, em vez de aprovar ou reprovar por engano."""

    def fail(messages: list) -> ValidationResult:
        """Simula uma queda de conexão com a Groq."""
        raise APIConnectionError(request=httpx.Request("POST", "https://api.groq.com"))

    with pytest.raises(LLMUnavailableError):
        ValidatorAgent(RunnableLambda(fail)).validate("x", [], [])
