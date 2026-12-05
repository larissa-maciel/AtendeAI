import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from langchain_core.messages import ToolMessage

from services.graph.tools import build_search_menu_tool
from services.graph.tools import search_menu as search_module
from services.graph.tools.search_menu import EMPTY_QUERY_TEXT, MENU_UNAVAILABLE_TEXT, NO_RESULTS_TEXT
from services.graph.utils.run_log import EVENT_ATTRIBUTE, GraphEvent
from tests.services.graph.conftest import MenuEnvironment


def run_search(env: MenuEnvironment, restaurant_id: int, query: str) -> ToolMessage:
    """Executa a tool como o `ToolNode` faria, com o restaurante vindo do estado."""
    tool = build_search_menu_tool(env.store, env.db)
    call = {
        "type": "tool_call",
        "name": "search_menu",
        "args": {"query": query, "restaurant_id": restaurant_id},
        "id": "call-1",
    }
    return tool.invoke(call)


def test_schema_shown_to_the_model_only_has_query(menu_env: MenuEnvironment) -> None:
    """O modelo só enxerga o parâmetro `query`: o restaurante não faz parte do schema da tool."""
    tool = build_search_menu_tool(menu_env.store, menu_env.db)

    properties = tool.tool_call_schema.model_json_schema()["properties"]

    assert set(properties) == {"query"}


def test_search_returns_dishes_with_text_and_artifact(menu_env: MenuEnvironment) -> None:
    """O texto que o modelo lê traz os ingredientes e o preço; o artifact traz os pratos estruturados."""
    message = run_search(menu_env, menu_env.first, "risoto com cogumelos")

    assert "Prato: Risoto de cogumelos" in message.content
    assert "Ingredientes: arroz, cogumelos, manteiga" in message.content
    assert "Preço: R$ 30,00" in message.content
    assert message.artifact[0].name == "Risoto de cogumelos"
    assert {dish.name for dish in message.artifact} == {
        "Risoto de cogumelos",
        "Lasanha",
        "Pudim",
    }


def test_search_never_returns_dishes_from_another_restaurant(menu_env: MenuEnvironment) -> None:
    """Buscar no restaurante 1 jamais traz pratos do restaurante 2, mesmo que a consulta os descreva."""
    message = run_search(menu_env, menu_env.first, "salmão grelhado de outro")

    names = {dish.name for dish in message.artifact}
    assert "Salmão grelhado" not in names
    assert "Lasanha de outro" not in names


def test_restaurant_without_index_has_empty_artifact(menu_env: MenuEnvironment) -> None:
    """Restaurante sem cardápio devolve o aviso de indisponível e nenhum prato."""
    message = run_search(menu_env, menu_env.empty, "risoto")

    assert message.content == MENU_UNAVAILABLE_TEXT
    assert message.artifact == []


def test_blank_query_asks_what_to_search(menu_env: MenuEnvironment) -> None:
    """Consulta vazia não chega ao índice e pede ao modelo o que buscar."""
    message = run_search(menu_env, menu_env.first, "   ")

    assert message.content == EMPTY_QUERY_TEXT
    assert message.artifact == []


def test_dishes_removed_from_sql_are_not_returned(menu_env: MenuEnvironment) -> None:
    """Se o índice aponta para um prato que não existe mais no SQL, a busca não o devolve."""
    from repositories import DishRepository

    DishRepository.replace_for_restaurant(menu_env.db, menu_env.first, [])
    menu_env.db.commit()

    message = run_search(menu_env, menu_env.first, "risoto")

    assert message.content == NO_RESULTS_TEXT
    assert message.artifact == []


def test_parallel_searches_do_not_share_the_session_at_the_same_time(
    menu_env: MenuEnvironment, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Várias buscas pedidas de uma vez leem o banco uma de cada vez, porque a sessão não é segura entre threads."""
    active = 0
    peak = 0
    guard = threading.Lock()
    real_get_many = search_module.DishRepository.get_many

    def probing_get_many(*args: object, **kwargs: object):
        """Mede quantas leituras acontecem ao mesmo tempo, com uma pausa para dar chance a uma corrida."""
        nonlocal active, peak
        with guard:
            active += 1
            peak = max(peak, active)
        time.sleep(0.05)
        try:
            return real_get_many(*args, **kwargs)
        finally:
            with guard:
                active -= 1

    monkeypatch.setattr(search_module.DishRepository, "get_many", probing_get_many)
    tool = build_search_menu_tool(menu_env.store, menu_env.db)
    calls = [
        {"type": "tool_call", "name": "search_menu", "id": str(n),
         "args": {"query": "risoto", "restaurant_id": menu_env.first}}
        for n in range(4)
    ]

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(tool.invoke, calls))

    assert peak == 1


def search_events(records: list[logging.LogRecord]) -> list[GraphEvent]:
    """Eventos de busca registrados na trilha."""
    return [getattr(record, EVENT_ATTRIBUTE) for record in records if record.msg == "search"]


def test_successful_search_is_logged_with_query_and_dishes(
    menu_env: MenuEnvironment, graph_records: list[logging.LogRecord]
) -> None:
    message = run_search(menu_env, menu_env.first, "  risoto com cogumelos  ")

    (event,) = search_events(graph_records)
    assert (event.fields["status"], event.fields["query"]) == ("ok", "risoto com cogumelos")
    assert event.fields["results"] == len(message.artifact)
    assert event.blocks == tuple(f"#{dish.id} {dish.name}" for dish in message.artifact)
    assert event.fields["seconds"] >= 0


def test_search_without_dishes_is_logged_as_no_results(
    menu_env: MenuEnvironment, graph_records: list[logging.LogRecord]
) -> None:
    from repositories import DishRepository

    DishRepository.replace_for_restaurant(menu_env.db, menu_env.first, [])
    menu_env.db.commit()
    run_search(menu_env, menu_env.first, "risoto")

    (event,) = search_events(graph_records)
    assert (event.fields["status"], event.fields["results"], event.blocks) == ("no_results", 0, ())


def test_search_in_a_restaurant_without_menu_is_logged_as_unavailable(
    menu_env: MenuEnvironment, graph_records: list[logging.LogRecord]
) -> None:
    run_search(menu_env, menu_env.empty, "risoto")

    (event,) = search_events(graph_records)
    assert event.fields["status"] == "menu_unavailable"


def test_blank_query_is_logged_as_empty_query(
    menu_env: MenuEnvironment, graph_records: list[logging.LogRecord]
) -> None:
    run_search(menu_env, menu_env.first, "   ")

    (event,) = search_events(graph_records)
    assert (event.fields["status"], event.fields["query"]) == ("empty_query", "")
