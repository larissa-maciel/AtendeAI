from decimal import Decimal

from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableLambda

from schemas import DishResponse
from services.graph.agents import ValidatorAgent
from services.graph.nodes import make_validator_node
from services.graph.schemas import ValidationResult
from services.graph.state import build_initial_state

DISH = DishResponse(
    id=1,
    position=0,
    name="Risoto",
    description=None,
    ingredients=["arroz"],
    price=Decimal("30.00"),
    category=None,
)


def run_node(verdict: ValidationResult | None, draft: str = "Recomendo o risoto.", attempt: int = 0):
    """Roda o nó com um validador falso que devolve o veredito, e conta quantas vezes ele foi chamado."""
    calls: list[list] = []

    def fake(messages: list) -> ValidationResult:
        """Guarda a chamada e devolve o veredito combinado."""
        calls.append(messages)
        return verdict

    node = make_validator_node(ValidatorAgent(RunnableLambda(fake)))
    state = build_initial_state(1, ["sem lactose"], [], "quero um risoto")
    state.update(draft=draft, attempt=attempt, dishes=[DISH])
    return node(state), calls


def test_approved_draft_becomes_the_final_answer() -> None:
    """Rascunho aprovado vira a resposta final e conta uma tentativa."""
    update, _ = run_node(ValidationResult(respect=True))

    assert update["final_answer"] == "Recomendo o risoto."
    assert update["attempt"] == 1
    assert "messages" not in update


def test_rejected_draft_adds_draft_and_feedback_to_the_conversation() -> None:
    """Rascunho reprovado entra na conversa seguido do feedback, e não vira resposta final."""
    verdict = ValidationResult(respect=False, feedback="Troque o prato.", violations=["Risoto: manteiga"])

    update, _ = run_node(verdict)

    draft, feedback = update["messages"]
    assert isinstance(draft, AIMessage) and draft.content == "Recomendo o risoto."
    assert isinstance(feedback, HumanMessage)
    assert "Troque o prato." in feedback.content
    assert "- Risoto: manteiga" in feedback.content
    assert "final_answer" not in update


def test_approval_with_listed_violations_is_treated_as_rejection() -> None:
    """Veredito que diz aprovado mas lista violações é tratado como reprovação, o lado seguro."""
    verdict = ValidationResult(respect=True, violations=["Risoto: manteiga"])

    update, _ = run_node(verdict)

    assert "final_answer" not in update
    assert update["attempt"] == 1
    assert update["validation"].respect is False


def test_last_rejection_does_not_add_a_correction_message() -> None:
    """Na terceira reprovação não há nova tentativa, então nenhum feedback é acrescentado."""
    update, _ = run_node(ValidationResult(respect=False, feedback="x"), attempt=2)

    assert update["attempt"] == 3
    assert "messages" not in update
    assert "final_answer" not in update


def test_empty_draft_is_rejected_without_calling_the_model() -> None:
    """Rascunho vazio é reprovado direto, sem gastar uma chamada ao validador."""
    update, calls = run_node(ValidationResult(respect=True), draft="")

    assert calls == []
    assert "final_answer" not in update
    assert update["messages"][0].content.startswith("[Revisão interna")


def test_validator_receives_dishes_from_the_state() -> None:
    """O validador recebe, no estado, os pratos reunidos de todas as buscas."""
    _, calls = run_node(ValidationResult(respect=True))

    assert "Nome: Risoto" in calls[0][1].content
