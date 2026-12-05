from collections.abc import Sequence
from dataclasses import dataclass, field

from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, ToolMessage
from langchain_core.tools import BaseTool

from core.llm_errors import llm_failures_as_unavailable
from schemas import DishResponse
from services.graph.agents.middleware import assistant_prompt, limit_searches
from services.graph.state import AssistantState


@dataclass(frozen=True)
class AssistantTurn:
    """O que uma tentativa do assistente produziu: o rascunho, os pratos que as buscas retornaram e quantas buscas e chamadas ao modelo ela fez."""

    draft: str
    dishes: list[DishResponse] = field(default_factory=list)
    searches: int = 0
    model_calls: int = 0


def extract_draft(messages: Sequence[AnyMessage]) -> str:
    """Texto do rascunho: a última mensagem do assistente, sem espaços nas pontas."""
    for message in reversed(messages):
        if isinstance(message, AIMessage):
            return str(message.text).strip()
    return ""


def extract_dishes(messages: Sequence[AnyMessage]) -> list[DishResponse]:
    """Reúne os pratos que as buscas da tentativa retornaram, sem repetir nenhum.

    A busca devolve os pratos como artifact da `ToolMessage`: o modelo lê só o
    texto, e o validador usa esses dados estruturados.
    """
    found: dict[int, DishResponse] = {}
    for message in messages:
        if isinstance(message, ToolMessage) and isinstance(message.artifact, list):
            for dish in message.artifact:
                if isinstance(dish, DishResponse):
                    found.setdefault(dish.id, dish)
    return list(found.values())


class AssistantAgent:
    """Assistente que conversa com o cliente e decide quando buscar no cardápio.

    Usa o agente do LangChain, que roda o laço modelo e tool até o modelo
    responder sem pedir busca. Recebe o modelo de chat e as tools já criados, o
    que permite trocá-los por versões falsas nos testes. O prompt (com as
    restrições do estado) e o limite de buscas vêm de middlewares.
    """

    def __init__(self, llm: BaseChatModel, tools: Sequence[BaseTool]) -> None:
        """Cria o agente com o modelo, as tools e os middlewares do assistente."""
        self.agent = create_agent(
            model=llm,
            tools=list(tools),
            middleware=[assistant_prompt, limit_searches],
            state_schema=AssistantState,
        )

    def respond(
        self,
        messages: Sequence[AnyMessage],
        restaurant_id: int,
        restrictions: Sequence[str],
    ) -> AssistantTurn:
        """Roda uma tentativa de resposta e devolve o rascunho e os pratos encontrados.

        Levanta `LLMUnavailableError` se a Groq falhar.
        """
        with llm_failures_as_unavailable():
            result = self.agent.invoke(
                {
                    "messages": list(messages),
                    "restaurant_id": restaurant_id,
                    "restrictions": list(restrictions),
                }
            )
        produced = result["messages"][len(messages) :]
        return AssistantTurn(
            draft=extract_draft(produced),
            dishes=extract_dishes(produced),
            searches=sum(isinstance(message, ToolMessage) for message in produced),
            model_calls=sum(isinstance(message, AIMessage) for message in produced),
        )
