from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from services.graph.agents import AssistantAgent
from services.graph.tools import build_search_menu_tool
from tests.fakes import ScriptedChatModel, ai_answer, ai_search
from tests.services.graph.conftest import MenuEnvironment


def make_agent(env: MenuEnvironment, *responses: AIMessage) -> tuple[AssistantAgent, ScriptedChatModel]:
    """Cria o assistente com um modelo falso que devolve as respostas combinadas, em ordem."""
    model = ScriptedChatModel(responses=list(responses))
    return AssistantAgent(model, [build_search_menu_tool(env.store, env.db)]), model


def ask(agent: AssistantAgent, restaurant_id: int, restrictions: list[str] | None = None):
    """Roda uma tentativa para a pergunta "quero um risoto"."""
    return agent.respond([HumanMessage(content="quero um risoto")], restaurant_id, restrictions or [])


def test_answer_without_search_has_no_dishes(menu_env: MenuEnvironment) -> None:
    """Uma saudação é respondida sem busca: o rascunho vem do modelo e nenhum prato é reunido."""
    agent, model = make_agent(menu_env, ai_answer("Olá! Em que posso ajudar?"))

    turn = agent.respond([HumanMessage(content="oi, tudo bem?")], menu_env.first, [])

    assert turn.draft == "Olá! Em que posso ajudar?"
    assert turn.dishes == []
    assert len(model.calls) == 1


def test_search_results_are_collected_from_the_tool_artifacts(menu_env: MenuEnvironment) -> None:
    """Os pratos de todas as buscas da tentativa chegam ao resultado, sem repetição."""
    agent, _ = make_agent(
        menu_env,
        ai_search("risoto", "c1"),
        ai_search("risoto cogumelos", "c2"),
        ai_answer("Recomendo o risoto de cogumelos."),
    )

    turn = ask(agent, menu_env.first)

    assert turn.draft == "Recomendo o risoto de cogumelos."
    names = [dish.name for dish in turn.dishes]
    assert sorted(names) == ["Lasanha", "Pudim", "Risoto de cogumelos"]


def test_restaurant_comes_from_state_not_from_the_model(menu_env: MenuEnvironment) -> None:
    """Mesmo que o modelo peça outro restaurante nos argumentos, a busca usa o do estado."""
    agent, _ = make_agent(
        menu_env,
        ai_search("salmão grelhado", restaurant_id=menu_env.second),
        ai_answer("Não temos salmão."),
    )

    turn = ask(agent, menu_env.first)

    assert "Salmão grelhado" not in {dish.name for dish in turn.dishes}
    assert {dish.name for dish in turn.dishes} <= {"Risoto de cogumelos", "Lasanha", "Pudim"}


def test_system_prompt_carries_the_restrictions_from_state(menu_env: MenuEnvironment) -> None:
    """O prompt de sistema é montado com as restrições do estado a cada chamada ao modelo."""
    agent, model = make_agent(menu_env, ai_answer("Olá"))

    ask(agent, menu_env.first, ["alergia a amendoim"])

    system = model.calls[0]["messages"][0]
    assert isinstance(system, SystemMessage)
    assert "- alergia a amendoim" in system.content


def test_fourth_search_is_not_offered_and_is_discarded(menu_env: MenuEnvironment) -> None:
    """Depois de 3 buscas o modelo é chamado sem tools, e um pedido de quarta busca não é executado."""
    agent, model = make_agent(
        menu_env,
        ai_search("risoto", "c1"),
        ai_search("lasanha", "c2"),
        ai_search("pudim", "c3"),
        ai_search("massa", "c4"),
    )

    turn = ask(agent, menu_env.first)

    assert [call["tools"] for call in model.calls] == [True, True, True, False]
    assert turn.draft == ""


def test_search_calls_beyond_the_remaining_budget_are_dropped(menu_env: MenuEnvironment) -> None:
    """Se o modelo pede mais buscas de uma vez do que o orçamento permite, só as que cabem são executadas."""
    many = AIMessage(
        content="",
        tool_calls=[
            {"name": "search_menu", "args": {"query": f"q{index}"}, "id": f"c{index}"}
            for index in range(5)
        ],
    )
    agent, model = make_agent(menu_env, many, ai_answer("Pronto."))

    turn = ask(agent, menu_env.first)

    assert turn.draft == "Pronto."
    seen = model.calls[1]["messages"]
    assert len([m for m in seen if isinstance(m, ToolMessage)]) == 3
