from collections.abc import Sequence
from dataclasses import dataclass

from langchain_core.exceptions import OutputParserException
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import Runnable

from core.llm_errors import llm_failures_as_unavailable
from schemas import DishResponse
from services.graph.prompts import VALIDATOR_SYSTEM_PROMPT, render_validator_input
from services.graph.schemas import ValidationResult

UNCONCLUSIVE_FEEDBACK = (
    "Não foi possível validar a resposta. Escreva-a de novo, citando apenas pratos "
    "encontrados na busca e mantendo a orientação de confirmar os ingredientes com a equipe."
)


@dataclass(frozen=True)
class Verdict:
    """Resultado de uma validação: o veredito e se o modelo respondeu no formato esperado.

    `conclusive` é falso quando a saída do modelo não seguiu o formato e o
    rascunho foi reprovado por segurança. Esse caso é registrado à parte na
    trilha, porque não é uma reprovação baseada no conteúdo do rascunho.
    """

    result: ValidationResult
    conclusive: bool = True


UNCONCLUSIVE_VERDICT = Verdict(
    ValidationResult(respect=False, feedback=UNCONCLUSIVE_FEEDBACK, violations=[]), conclusive=False
)


class ValidatorAgent:
    """Confere o rascunho do assistente contra as restrições e os pratos que a busca retornou.

    Recebe o LLM já configurado para devolver `ValidationResult`, o que permite
    trocá-lo por uma versão falsa nos testes. Quando o modelo devolve algo que
    não segue o formato, o rascunho é reprovado: resposta não validada nunca
    é entregue.
    """

    def __init__(self, structured_llm: Runnable[list, ValidationResult]) -> None:
        """Guarda o LLM com saída estruturada."""
        self.structured_llm = structured_llm

    def validate(
        self,
        draft: str,
        restrictions: Sequence[str],
        dishes: Sequence[DishResponse],
    ) -> Verdict:
        """Devolve o veredito sobre o rascunho e se ele veio no formato esperado.

        Levanta `LLMUnavailableError` se a Groq falhar.
        """
        messages = [
            SystemMessage(content=VALIDATOR_SYSTEM_PROMPT),
            HumanMessage(content=render_validator_input(draft, restrictions, dishes)),
        ]
        try:
            with llm_failures_as_unavailable():
                result = self.structured_llm.invoke(messages)
        except OutputParserException:
            return UNCONCLUSIVE_VERDICT
        if result is None:
            return UNCONCLUSIVE_VERDICT
        return Verdict(result)
