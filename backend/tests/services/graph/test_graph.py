import pytest
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableLambda

from services.graph.graph import build_graph
from services.graph.prompts import SAFE_FALLBACK_ANSWER
from services.graph.schemas import ValidationResult
from services.graph.state import build_initial_state
from services.graph.tools import search_menu as search_module
from tests.fakes import ScriptedChatModel, ai_answer, ai_search
from tests.services.graph.conftest import MenuEnvironment

APPROVED = ValidationResult(respect=True)
REJECTED = ValidationResult(
    respect=False, feedback="Recomende outro prato.", violations=["Lasanha: queijo parmesão"]
)


def run_graph(
    env: MenuEnvironment,
    assistant_responses: list[AIMessage],
    verdicts: list[ValidationResult],
    restaurant_id: int | None = None,
    restrictions: list[str] | None = None,
    history: list[tuple[str, str]] | None = None,
):
    """Roda o grafo com modelos falsos e devolve o estado final, o assistente e as entradas do validador."""
    assistant = ScriptedChatModel(responses=list(assistant_responses))
    validator_inputs: list[list] = []
    pending = list(verdicts)

    def fake_validator(messages: list) -> ValidationResult:
        """Guarda a entrada e devolve o próximo veredito combinado."""
        validator_inputs.append(messages)
        return pending.pop(0)

    graph = build_graph(assistant, RunnableLambda(fake_validator), env.store, env.db)
    state = build_initial_state(
        restaurant_id or env.first, restrictions or [], history or [], "quero um risoto"
    )
    return graph.invoke(state), assistant, validator_inputs


def test_approved_on_the_first_attempt(menu_env: MenuEnvironment) -> None:
    """Aprovada na primeira tentativa, a resposta do assistente é entregue sem correção."""
    final, assistant, validator_inputs = run_graph(
        menu_env,
        [ai_search("risoto"), ai_answer("Recomendo o risoto de cogumelos.")],
        [APPROVED],
    )

    assert final["final_answer"] == "Recomendo o risoto de cogumelos."
    assert final["attempt"] == 1
    assert len(validator_inputs) == 1
    assert len(assistant.calls) == 2


def test_rejected_then_corrected_delivers_only_the_second_answer(menu_env: MenuEnvironment) -> None:
    """Reprovada e depois aprovada: o cliente recebe só a segunda, e o assistente vê o feedback."""
    final, assistant, _ = run_graph(
        menu_env,
        [ai_search("lasanha"), ai_answer("Recomendo a lasanha."), ai_answer("Recomendo o risoto.")],
        [REJECTED, APPROVED],
    )

    assert final["final_answer"] == "Recomendo o risoto."
    assert final["attempt"] == 2
    second_attempt = assistant.calls[-1]["messages"]
    assert any(
        isinstance(m, AIMessage) and m.content == "Recomendo a lasanha." for m in second_attempt
    )
    assert any(
        isinstance(m, HumanMessage) and "Recomende outro prato." in m.content for m in second_attempt
    )


def test_three_rejections_deliver_the_safe_answer(menu_env: MenuEnvironment) -> None:
    """Depois de três reprovações, o cliente recebe a resposta segura fixa, nunca um rascunho reprovado."""
    final, _, validator_inputs = run_graph(
        menu_env,
        [ai_answer("Rascunho 1."), ai_answer("Rascunho 2."), ai_answer("Rascunho 3.")],
        [REJECTED, REJECTED, REJECTED],
    )

    assert final["final_answer"] == SAFE_FALLBACK_ANSWER
    assert final["attempt"] == 3
    assert len(validator_inputs) == 3


def test_worst_case_runs_without_hitting_step_limits(menu_env: MenuEnvironment) -> None:
    """Três tentativas com três buscas cada, todas reprovadas, terminam na resposta segura."""
    script: list[AIMessage] = []
    for attempt in range(3):
        for number in range(3):
            script.append(ai_search("risoto", f"c{attempt}{number}"))
        script.append(ai_answer(f"Rascunho {attempt}."))

    final, assistant, _ = run_graph(menu_env, script, [REJECTED, REJECTED, REJECTED])

    assert final["final_answer"] == SAFE_FALLBACK_ANSWER
    assert len(assistant.calls) == 12


def test_searches_restart_on_each_attempt(menu_env: MenuEnvironment) -> None:
    """Cada tentativa tem o próprio limite de três buscas, com as tools ligadas de novo."""
    script = [
        ai_search("a", "c1"),
        ai_search("b", "c2"),
        ai_search("c", "c3"),
        ai_answer("Rascunho 1."),
        ai_search("d", "c4"),
        ai_answer("Rascunho 2."),
    ]

    _, assistant, _ = run_graph(menu_env, script, [REJECTED, APPROVED])

    assert [call["tools"] for call in assistant.calls] == [True, True, True, False, True, True]


def test_validator_sees_dishes_from_every_attempt(
    menu_env: MenuEnvironment, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Na segunda tentativa, o validador recebe os pratos buscados nas duas tentativas."""
    monkeypatch.setattr(search_module, "SEARCH_RESULT_LIMIT", 1)
    _, _, validator_inputs = run_graph(
        menu_env,
        [
            ai_search("lasanha", "c1"),
            ai_answer("Recomendo a lasanha."),
            ai_search("pudim", "c2"),
            ai_answer("Recomendo o pudim."),
        ],
        [REJECTED, APPROVED],
    )

    first = validator_inputs[0][1].content
    second = validator_inputs[1][1].content
    assert "Nome: Pudim" not in first
    assert "Nome: Lasanha" in second
    assert "Nome: Pudim" in second


def test_greeting_is_answered_without_searching(menu_env: MenuEnvironment) -> None:
    """Uma saudação passa direto ao validador, sem nenhuma busca."""
    final, assistant, validator_inputs = run_graph(
        menu_env, [ai_answer("Olá! Como posso ajudar?")], [APPROVED]
    )

    assert final["final_answer"] == "Olá! Como posso ajudar?"
    assert final["dishes"] == []
    assert "a busca não retornou nenhum prato" in validator_inputs[0][1].content
    assert len(assistant.calls) == 1


def test_restaurant_without_menu_returns_no_dishes(menu_env: MenuEnvironment) -> None:
    """Restaurante sem cardápio: a busca avisa que não há cardápio e nenhum prato chega ao validador."""
    final, assistant, _ = run_graph(
        menu_env,
        [ai_search("risoto"), ai_answer("O cardápio ainda não está disponível.")],
        [APPROVED],
        restaurant_id=menu_env.empty,
    )

    assert final["dishes"] == []
    tool_message = assistant.calls[1]["messages"][-1]
    assert "ainda não está disponível" in tool_message.content


def test_model_cannot_search_another_restaurant(menu_env: MenuEnvironment) -> None:
    """Mesmo pedindo o restaurante 2 nos argumentos da tool, o grafo só enxerga o cardápio do restaurante do estado."""
    final, _, _ = run_graph(
        menu_env,
        [
            ai_search("salmão", restaurant_id=menu_env.second),
            ai_answer("Não temos salmão."),
        ],
        [APPROVED],
    )

    assert "Salmão grelhado" not in {dish.name for dish in final["dishes"]}


def test_history_and_restrictions_reach_the_assistant(menu_env: MenuEnvironment) -> None:
    """O assistente recebe as trocas anteriores e as restrições do estado no prompt de sistema."""
    _, assistant, _ = run_graph(
        menu_env,
        [ai_answer("Sim, leva cebola.")],
        [APPROVED],
        restrictions=["sem cebola"],
        history=[("quero um risoto", "Recomendo o Risoto de cogumelos.")],
    )

    messages = assistant.calls[0]["messages"]
    assert "- sem cebola" in messages[0].content
    assert [m.content for m in messages[1:]] == [
        "quero um risoto",
        "Recomendo o Risoto de cogumelos.",
        "quero um risoto",
    ]
