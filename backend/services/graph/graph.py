from langchain_core.language_models import BaseChatModel
from langchain_core.runnables import Runnable
from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from core.settings import settings
from services.graph.agents import AssistantAgent, ValidatorAgent
from services.graph.nodes import (
    fallback_node,
    make_assistant_node,
    make_validator_node,
    route_after_validator,
)
from services.graph.schemas import ValidationResult
from services.graph.state import GraphState
from services.graph.tools import build_search_menu_tool
from services.graph.utils.llm import get_llm
from services.ingestion.rag import DishIndexStore


def build_graph(
    assistant_llm: BaseChatModel,
    validator_llm: Runnable[list, ValidationResult],
    index_store: DishIndexStore,
    db: Session,
):
    """Monta o grafo do assistente com as dependências injetadas.

    O fluxo é: o agente assistente gera um rascunho, buscando no cardápio se
    precisar; o validador julga o rascunho; aprovado, o grafo termina;
    reprovado, volta ao assistente com o feedback; na terceira reprovação, a
    resposta segura fixa é entregue.
    """
    search_menu = build_search_menu_tool(index_store, db)
    graph = StateGraph(GraphState)
    graph.add_node("assistant", make_assistant_node(AssistantAgent(assistant_llm, [search_menu])))
    graph.add_node("validator", make_validator_node(ValidatorAgent(validator_llm)))
    graph.add_node("fallback", fallback_node)
    graph.add_edge(START, "assistant")
    graph.add_edge("assistant", "validator")
    graph.add_conditional_edges("validator", route_after_validator, ["assistant", "fallback", END])
    graph.add_edge("fallback", END)
    return graph.compile()


def build_default_graph(index_store: DishIndexStore, db: Session):
    """Monta o grafo de produção, com os modelos da Groq configurados para cada papel.

    O validador usa `json_schema`: o método padrão de saída estruturada, por
    tool calling, falha com o `gpt-oss`.
    """
    assistant_llm = get_llm(settings.assistant_model)
    validator_llm = get_llm(settings.validator_model).with_structured_output(
        ValidationResult, method="json_schema"
    )
    return build_graph(assistant_llm, validator_llm, index_store, db)
