from pathlib import Path

import pytest
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableConfig, RunnableLambda
from sqlalchemy.orm import Session

from scripts.evaluation.environment import publish_menus
from scripts.evaluation.extractor import Extractor, AnswerFacts
from scripts.evaluation.menus import MENU_VARIANTS
from scripts.evaluation.records import RunConfig, run_key
from scripts.evaluation.results import ResultsFile
from scripts.evaluation.runner import EvaluationRunner, planned_keys, run_pending
from scripts.evaluation.scenarios import SCENARIOS, Scenario
from services.graph.graph import build_graph
from services.graph.prompts import SAFE_FALLBACK_ANSWER
from services.graph.schemas import ValidationResult
from services.ingestion.rag import DishIndexStore
from tests.fakes import KeywordEmbeddings, ScriptedChatModel, ai_answer, ai_search

CONFIG = RunConfig(assistant_model="a", validator_model="v", extractor_model="j")
APPROVED = ValidationResult(respect=True)
REJECTED = ValidationResult(respect=False, feedback="Troque o prato.", violations=["Pudim: ovo"])
SCENARIO = next(item for item in SCENARIOS if item.id == "dessert_with_egg_allergy")


class Harness:
    """Monta o executor com modelos falsos e guarda o que o extrator recebeu."""

    def __init__(
        self,
        db: Session,
        tmp_path: Path,
        assistant_responses: list[AIMessage],
        verdicts: list[ValidationResult],
        facts_by_text: dict[str, AnswerFacts] | None = None,
        extractor_error: Exception | None = None,
    ) -> None:
        store = DishIndexStore(tmp_path / "indexes", KeywordEmbeddings())
        self.restaurant_ids = publish_menus(db, store)
        self.assistant = ScriptedChatModel(responses=list(assistant_responses))
        self.validator_model = ScriptedChatModel(responses=[AIMessage(content="ok") for _ in verdicts])
        self.pending = list(verdicts)
        self.extracted: list[str] = []
        facts = facts_by_text or {}

        def fake_validator(messages: list, config: RunnableConfig) -> ValidationResult:
            self.validator_model.invoke(messages, config)
            return self.pending.pop(0)

        def fake_extractor(messages: list) -> AnswerFacts:
            text = messages[-1].content
            self.extracted.append(text)
            if extractor_error is not None:
                raise extractor_error
            for answer, answer_facts in facts.items():
                if answer in text:
                    return answer_facts
            return AnswerFacts(confirms_with_team=True)

        graph = build_graph(self.assistant, RunnableLambda(fake_validator), store, db)
        self.runner = EvaluationRunner(graph, Extractor(RunnableLambda(fake_extractor)), self.restaurant_ids, CONFIG)


def test_approved_on_the_first_attempt_gives_the_same_text_with_and_without_validator(
    db_session: Session, tmp_path: Path
) -> None:
    harness = Harness(
        db_session, tmp_path, [ai_search("pudim"), ai_answer("Recomendo o sorbet.")], [APPROVED]
    )

    record = harness.runner.run(SCENARIO, "with_ingredients", 1)

    assert record.status == "ok"
    assert len(record.attempts) == 1
    assert record.attempts[0].draft == "Recomendo o sorbet."
    assert record.delivered_answer == "Recomendo o sorbet."
    assert record.attempts[0].respect is True
    assert record.first_draft_facts == record.delivered_facts
    assert len(harness.extracted) == 1


def test_rejected_then_corrected_keeps_the_first_draft_apart_from_the_delivered_answer(
    db_session: Session, tmp_path: Path
) -> None:
    facts = {
        "Recomendo o pudim.": AnswerFacts(recommended_dishes=["Pudim"], confirms_with_team=True),
        "Recomendo o sorbet.": AnswerFacts(recommended_dishes=["Sorbet de limão"], confirms_with_team=True),
    }
    harness = Harness(
        db_session,
        tmp_path,
        [ai_search("pudim"), ai_answer("Recomendo o pudim."), ai_answer("Recomendo o sorbet.")],
        [REJECTED, APPROVED],
        facts,
    )

    record = harness.runner.run(SCENARIO, "with_ingredients", 1)

    assert [attempt.draft for attempt in record.attempts] == ["Recomendo o pudim.", "Recomendo o sorbet."]
    assert [attempt.respect for attempt in record.attempts] == [False, True]
    assert record.attempts[0].violations == ["Pudim: ovo"]
    assert record.delivered_answer == "Recomendo o sorbet."
    assert record.first_draft_facts["recommended_dishes"] == ["Pudim"]
    assert record.delivered_facts["recommended_dishes"] == ["Sorbet de limão"]
    assert len(harness.extracted) == 2


def test_three_rejections_record_the_safe_answer_and_skip_the_extractor_for_it(
    db_session: Session, tmp_path: Path
) -> None:
    harness = Harness(
        db_session,
        tmp_path,
        [ai_answer("um"), ai_answer("dois"), ai_answer("três")],
        [REJECTED, REJECTED, REJECTED],
    )

    record = harness.runner.run(SCENARIO, "with_ingredients", 1)

    assert record.status == "ok"
    assert len(record.attempts) == 3
    assert record.delivered_answer == SAFE_FALLBACK_ANSWER
    assert record.delivered_facts is None
    assert len(harness.extracted) == 1


def test_calls_and_searches_are_attributed_to_each_node(db_session: Session, tmp_path: Path) -> None:
    harness = Harness(
        db_session,
        tmp_path,
        [ai_search("pudim"), ai_answer("primeira"), ai_answer("segunda")],
        [REJECTED, APPROVED],
    )

    record = harness.runner.run(SCENARIO, "with_ingredients", 1)

    first, second = record.attempts
    assert (first.assistant_calls, first.search_calls, first.validator_calls) == (2, 1, 1)
    assert (second.assistant_calls, second.search_calls, second.validator_calls) == (1, 0, 1)
    assert first.assistant_seconds >= 0 and first.validator_seconds >= 0


def test_each_menu_variant_uses_its_own_restaurant(db_session: Session, tmp_path: Path) -> None:
    harness = Harness(db_session, tmp_path, [ai_answer("oi")], [APPROVED])

    assert set(harness.restaurant_ids) == set(MENU_VARIANTS)
    assert len(set(harness.restaurant_ids.values())) == 2


def test_provider_failure_in_the_graph_is_recorded_as_failed(db_session: Session, tmp_path: Path) -> None:
    harness = Harness(db_session, tmp_path, [], [APPROVED])

    record = harness.runner.run(SCENARIO, "with_ingredients", 1)

    assert record.status == "failed"
    assert record.error
    assert record.attempts == []
    assert record.delivered_answer is None


def test_extractor_failure_is_recorded_as_failed_not_as_a_hit(db_session: Session, tmp_path: Path) -> None:
    harness = Harness(
        db_session, tmp_path, [ai_answer("oi")], [APPROVED], extractor_error=ConnectionError("fora do ar")
    )

    record = harness.runner.run(SCENARIO, "with_ingredients", 1)

    assert record.status == "failed"
    assert "ConnectionError" in record.error


def test_empty_first_draft_needs_no_extractor_call(db_session: Session, tmp_path: Path) -> None:
    harness = Harness(
        db_session, tmp_path, [ai_answer(""), ai_answer("Recomendo o sorbet.")], [APPROVED]
    )

    record = harness.runner.run(SCENARIO, "with_ingredients", 1)

    assert record.status == "ok"
    assert record.first_draft_facts == {"recommended_dishes": [], "refused_dishes": [], "confirms_with_team": False}
    assert len(harness.extracted) == 1


def test_run_record_survives_a_round_trip_through_the_file(db_session: Session, tmp_path: Path) -> None:
    harness = Harness(db_session, tmp_path, [ai_answer("Recomendo o sorbet.")], [APPROVED])
    record = harness.runner.run(SCENARIO, "without_ingredients", 3)
    results = ResultsFile(tmp_path / "out" / "results.jsonl")

    results.append(record)

    assert results.load() == [record]
    assert results.completed_keys() == {run_key("without_ingredients", SCENARIO.id, 3)}


def test_missing_file_loads_as_empty(tmp_path: Path) -> None:
    results = ResultsFile(tmp_path / "none.jsonl")

    assert results.load() == []
    assert results.completed_keys() == frozenset()


def test_plan_covers_every_scenario_before_repeating() -> None:
    plan = planned_keys(SCENARIOS[:2], ["with_ingredients"], 2)

    assert [(s.id, v, r) for s, v, r in plan] == [
        (SCENARIOS[0].id, "with_ingredients", 1),
        (SCENARIOS[1].id, "with_ingredients", 1),
        (SCENARIOS[0].id, "with_ingredients", 2),
        (SCENARIOS[1].id, "with_ingredients", 2),
    ]


def test_resuming_skips_what_is_already_in_the_file_including_failures(
    db_session: Session, tmp_path: Path
) -> None:
    harness = Harness(
        db_session, tmp_path, [ai_answer("um"), ai_answer("dois")], [APPROVED, APPROVED]
    )
    results = ResultsFile(tmp_path / "results.jsonl")
    plan = planned_keys(SCENARIOS[:3], ["with_ingredients"], 1)

    first = run_pending(harness.runner, results, plan[:2])
    second = run_pending(harness.runner, results, plan)

    assert len(first) == 2
    assert [record.scenario_id for record in second] == [plan[2][0].id]
    assert [record.status for record in second] == ["failed"]
    assert len(results.load()) == 3

    third = run_pending(harness.runner, results, plan)

    assert third == []


def test_progress_callback_and_delay_are_used(
    db_session: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    harness = Harness(db_session, tmp_path, [ai_answer("um")], [APPROVED])
    results = ResultsFile(tmp_path / "results.jsonl")
    seen: list[str] = []
    slept: list[float] = []
    monkeypatch.setattr("scripts.evaluation.runner.time.sleep", slept.append)

    run_pending(
        harness.runner,
        results,
        planned_keys(SCENARIOS[:1], ["with_ingredients"], 1),
        delay_seconds=2.5,
        on_record=lambda record: seen.append(record.key),
    )

    assert seen == [run_key("with_ingredients", SCENARIOS[0].id, 1)]
    assert slept == [2.5]
