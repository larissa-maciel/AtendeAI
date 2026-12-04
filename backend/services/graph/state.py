from collections.abc import Sequence
from typing import Annotated

from langchain.agents import AgentState
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage
from langgraph.graph.message import add_messages
from typing_extensions import TypedDict

from schemas import DishResponse
from services.graph.schemas import ValidationResult


class AssistantState(AgentState):
    """Estado do agente assistente: as mensagens e o que as tools e o prompt leem do banco.

    `restaurant_id` e `restrictions` vêm do SQL, resolvidos pela rota antes de
    qualquer chamada ao LLM. A tool de busca lê o restaurante daqui, e não de
    um argumento escolhido pelo modelo.
    """

    restaurant_id: int
    restrictions: list[str]


def merge_dishes(current: list[DishResponse], new: list[DishResponse]) -> list[DishResponse]:
    """Junta os pratos já encontrados com os novos, sem repetir nenhum, mantendo a ordem."""
    merged = {dish.id: dish for dish in current}
    for dish in new:
        merged.setdefault(dish.id, dish)
    return list(merged.values())


class GraphState(TypedDict):
    """Estado de uma execução do grafo, que dura uma mensagem do cliente.

    `messages` guarda só a conversa: o histórico, a pergunta atual e, depois
    de cada reprovação, o rascunho reprovado e o feedback. `draft` é o rascunho
    da tentativa atual e `dishes` reúne os pratos retornados pelas buscas de
    todas as tentativas, que o validador usa para conferir o que foi citado.
    `attempt` conta as respostas já validadas. `final_answer` só é preenchido
    por uma resposta aprovada ou pela resposta segura.
    """

    messages: Annotated[list[AnyMessage], add_messages]
    restaurant_id: int
    restrictions: list[str]
    attempt: int
    draft: str
    dishes: Annotated[list[DishResponse], merge_dishes]
    validation: ValidationResult | None
    final_answer: str | None


def build_initial_state(
    restaurant_id: int,
    restrictions: Sequence[str],
    history: Sequence[tuple[str, str]],
    content: str,
) -> GraphState:
    """Monta o estado inicial a partir do que o banco devolveu.

    `history` são as trocas anteriores da conversa, da mais antiga para a mais
    recente, como pares (mensagem do cliente, resposta entregue).
    """
    messages: list[AnyMessage] = []
    for user_message, ai_message in history:
        messages.append(HumanMessage(content=user_message))
        messages.append(AIMessage(content=ai_message))
    messages.append(HumanMessage(content=content))
    return GraphState(
        messages=messages,
        restaurant_id=restaurant_id,
        restrictions=list(restrictions),
        attempt=0,
        draft="",
        dishes=[],
        validation=None,
        final_answer=None,
    )
