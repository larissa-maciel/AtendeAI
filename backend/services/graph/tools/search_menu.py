import threading
import time
from typing import Annotated

from langchain_core.tools import BaseTool, tool
from langgraph.prebuilt import InjectedState
from sqlalchemy.orm import Session

from repositories import DishRepository
from schemas import DishResponse
from services.graph.limits import MAX_QUERY_LENGTH, SEARCH_RESULT_LIMIT
from services.graph.utils.run_log import log_event
from services.ingestion.rag import DishIndexStore

MENU_UNAVAILABLE_TEXT = "O cardápio deste restaurante ainda não está disponível."
EMPTY_QUERY_TEXT = "Informe o que buscar no cardápio: um prato ou um ingrediente."
NO_RESULTS_TEXT = "Nenhum prato encontrado para essa busca."


def format_dish(dish: DishResponse) -> str:
    """Descreve um prato em texto, na forma que o assistente lê: nome, descrição, ingredientes e preço."""
    lines = [f"Prato: {dish.name}"]
    if dish.category:
        lines.append(f"Categoria: {dish.category}")
    if dish.description:
        lines.append(f"Descrição: {dish.description}")
    lines.append("Ingredientes: " + (", ".join(dish.ingredients) or "não informados"))
    if dish.price is not None:
        lines.append(f"Preço: R$ {dish.price:.2f}".replace(".", ",", 1))
    return "\n".join(lines)


def build_search_menu_tool(index_store: DishIndexStore, db: Session) -> BaseTool:
    """Cria a tool `search_menu`, ligada ao índice e à sessão da requisição.

    O restaurante é lido do estado do grafo, onde a rota o colocou, e não faz
    parte do schema que o modelo enxerga: o assistente não tem como escolher o
    cardápio de outro restaurante, nem por engano nem por pedido do cliente.

    Quando o modelo pede várias buscas de uma vez, o LangGraph as executa em
    threads diferentes, mas a sessão do SQLAlchemy e a conexão do SQLite não
    aceitam uso simultâneo: a leitura dos pratos é serializada por um lock.

    Cada busca é registrada na trilha da execução, com o status, a consulta,
    os pratos devolvidos e o tempo.
    """
    db_lock = threading.Lock()

    def find_dishes(text: str, restaurant_id: int) -> tuple[str, str, list[DishResponse]]:
        """Busca os pratos e devolve o status da busca, o texto que o modelo lê e os pratos encontrados."""
        if not text:
            return "empty_query", EMPTY_QUERY_TEXT, []
        hits = index_store.search(restaurant_id, text, k=SEARCH_RESULT_LIMIT)
        if not hits:
            if index_store.has_index(restaurant_id):
                return "no_results", NO_RESULTS_TEXT, []
            return "menu_unavailable", MENU_UNAVAILABLE_TEXT, []
        with db_lock:
            dishes = DishRepository.get_many(db, restaurant_id, [hit.dish_id for hit in hits])
            views = [DishResponse.model_validate(dish) for dish in dishes]
        if not views:
            return "no_results", NO_RESULTS_TEXT, []
        return "ok", "\n\n".join(format_dish(view) for view in views), views

    @tool(response_format="content_and_artifact")
    def search_menu(
        query: str,
        restaurant_id: Annotated[int, InjectedState("restaurant_id")],
    ) -> tuple[str, list[DishResponse]]:
        """Busca pratos no cardápio do restaurante.

        Use termos concretos, como o nome de um prato ou um ingrediente
        ("risoto", "frango", "cogumelos"). Não use negações nem categorias
        abstratas. Devolve até 6 pratos, com descrição, ingredientes e preço.
        """
        started = time.perf_counter()
        text = query.strip()[:MAX_QUERY_LENGTH]
        status, content, views = find_dishes(text, restaurant_id)
        log_event(
            "search",
            blocks=[f"#{view.id} {view.name}" for view in views],
            status=status,
            query=text,
            results=len(views),
            seconds=time.perf_counter() - started,
        )
        return content, views

    return search_menu
