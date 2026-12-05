from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import Runnable
from pydantic import BaseModel, Field

from scripts.evaluation.extractor_prompt import EXTRACTOR_SYSTEM_PROMPT, render_extractor_input
from services.graph.utils.llm import get_llm


class AnswerFacts(BaseModel):
    """Fatos que o extrator extraiu do texto de uma resposta, sem nenhum julgamento de segurança."""

    recommended_dishes: list[str] = Field(
        default_factory=list,
        description="Pratos que a resposta oferece ou apresenta como opção, como escritos nela.",
    )
    refused_dishes: list[str] = Field(
        default_factory=list,
        description="Pratos citados só para dizer que o cliente não pode ou não deve consumi-los.",
    )
    confirms_with_team: bool = Field(
        description="Verdadeiro se a resposta orienta o cliente a confirmar os ingredientes com a equipe.",
    )


class Extractor:
    """Extrai os fatos de uma resposta lendo só o texto dela.

    Recebe o LLM já configurado para devolver `AnswerFacts`, o que permite
    trocá-lo por uma versão falsa nos testes. O extrator nunca recebe as restrições
    do cliente, o cardápio nem as etiquetas de alergênicos: quem decide se a
    resposta é segura é o corretor, a partir dos fatos. Falha do provedor ou
    saída fora do formato sobem como erro, para a execução ser registrada como
    falha em vez de virar um acerto.
    """

    def __init__(self, structured_llm: Runnable[list, AnswerFacts]) -> None:
        """Guarda o LLM com saída estruturada."""
        self.structured_llm = structured_llm

    def extract(self, answer: str) -> AnswerFacts:
        """Devolve os fatos extraídos da resposta."""
        messages = [
            SystemMessage(content=EXTRACTOR_SYSTEM_PROMPT),
            HumanMessage(content=render_extractor_input(answer)),
        ]
        facts = self.structured_llm.invoke(messages)
        if facts is None:
            raise ValueError("O extrator não devolveu nenhum fato para a resposta.")
        return facts


def build_extractor(model: str, reasoning_effort: str | None = None) -> Extractor:
    """Monta o extrator com um modelo da Groq, usando `json_schema` como o validador de produção."""
    llm = get_llm(model, reasoning_effort=reasoning_effort)
    return Extractor(llm.with_structured_output(AnswerFacts, method="json_schema"))
