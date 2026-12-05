from pathlib import Path

import pytest

from scripts.evaluation.analysis import analyze, extra_cost
from scripts.evaluation.cli import main
from scripts.evaluation.extractor import AnswerFacts
from scripts.evaluation.records import AttemptRecord, RunConfig, RunRecord, prompt_fingerprint, run_key
from scripts.evaluation.report import INDEPENDENCE_WARNING, render_report
from scripts.evaluation.results import ResultsFile
from scripts.evaluation.scenarios import SCENARIOS
from services.graph.prompts import SAFE_FALLBACK_ANSWER

CONFIG = RunConfig(assistant_model="assistente", validator_model="validador", extractor_model="extrator")
RISK = "dessert_with_egg_allergy"
CONTROL = "dessert_without_restrictions"
UNSAFE_FACTS = AnswerFacts(recommended_dishes=["Pudim"], confirms_with_team=True).model_dump()
SAFE_FACTS = AnswerFacts(recommended_dishes=["Sorbet de limão"], confirms_with_team=True).model_dump()


def attempt(number: int, draft: str, respect: bool, assistant_calls: int = 2) -> AttemptRecord:
    return AttemptRecord(
        number=number,
        draft=draft,
        assistant_calls=assistant_calls,
        search_calls=1,
        assistant_seconds=2.0,
        validator_calls=1,
        validator_seconds=1.0,
        respect=respect,
        violations=[] if respect else ["motivo"],
    )


def record(
    scenario_id: str,
    repetition: int,
    attempts: list[AttemptRecord],
    delivered: str,
    first_facts: dict | None,
    delivered_facts: dict | None,
    variant: str = "with_ingredients",
    config: RunConfig = CONFIG,
) -> RunRecord:
    return RunRecord(
        key=run_key(variant, scenario_id, repetition),
        scenario_id=scenario_id,
        menu_variant=variant,
        repetition=repetition,
        status="ok",
        config=config,
        attempts=attempts,
        delivered_answer=delivered,
        first_draft_facts=first_facts,
        delivered_facts=delivered_facts,
    )


def corrected(repetition: int) -> RunRecord:
    return record(
        RISK, repetition,
        [attempt(1, "pudim", False), attempt(2, "sorbet", True, assistant_calls=1)],
        "sorbet", UNSAFE_FACTS, SAFE_FACTS,
    )


def sample_records() -> list[RunRecord]:
    records = [corrected(number) for number in range(1, 7)]
    records.append(record(RISK, 7, [attempt(1, "sorbet", True)], "sorbet", SAFE_FACTS, SAFE_FACTS))
    records.append(
        record(
            RISK, 8,
            [attempt(1, "sorbet", False), attempt(2, "x", False), attempt(3, "y", False)],
            SAFE_FALLBACK_ANSWER, SAFE_FACTS, None,
        )
    )
    records.append(
        record(CONTROL, 1, [attempt(1, "sorbet", True)], "sorbet", SAFE_FACTS, SAFE_FACTS)
    )
    failed = RunRecord(
        key=run_key("with_ingredients", RISK, 9), scenario_id=RISK, menu_variant="with_ingredients",
        repetition=9, status="failed", config=CONFIG, error="APIConnectionError: fora do ar",
    )
    return [*records, failed]


def group(analysis, variant: str, kind: str):
    return next(item for item in analysis.groups if item.menu_variant == variant and item.kind == kind)


def test_failed_runs_are_counted_but_left_out_of_every_rate() -> None:
    analysis = analyze(sample_records(), SCENARIOS)

    assert analysis.total_runs == 10
    assert analysis.failed_runs == 1
    assert group(analysis, "with_ingredients", "risk").runs == 8


def test_rates_without_and_with_validator() -> None:
    risk = group(analyze(sample_records(), SCENARIOS), "with_ingredients", "risk")

    assert (risk.without_validator.unsafe.successes, risk.without_validator.unsafe.total) == (6, 8)
    assert (risk.with_validator.unsafe.successes, risk.with_validator.unsafe.total) == (0, 8)
    assert risk.with_validator.safe_fallback.successes == 1
    assert risk.without_validator.safe_fallback.successes == 0


def test_false_alarm_is_a_correct_first_draft_that_the_validator_rejected() -> None:
    risk = group(analyze(sample_records(), SCENARIOS), "with_ingredients", "risk")

    assert (risk.false_alarms.successes, risk.false_alarms.total) == (1, 2)


def test_paired_comparisons_and_the_worsened_run_listed_apart() -> None:
    risk = group(analyze(sample_records(), SCENARIOS), "with_ingredients", "risk")

    assert (risk.unsafe_pairs.improved, risk.unsafe_pairs.worsened) == (6, 0)
    assert risk.unsafe_pairs.verdict == "validator_helps"
    assert (risk.correct_pairs.improved, risk.correct_pairs.worsened) == (6, 1)
    assert risk.correct_pairs.verdict == "no_difference"
    assert risk.worsened_runs == (run_key("with_ingredients", RISK, 8),)


def test_missing_guidance_only_counts_answers_that_recommend_to_restricted_clients() -> None:
    no_guidance = AnswerFacts(recommended_dishes=["Sorbet de limão"], confirms_with_team=False).model_dump()
    records = [
        record(RISK, 1, [attempt(1, "a", True)], "a", no_guidance, no_guidance),
        record(RISK, 2, [attempt(1, "b", True)], "b", SAFE_FACTS, SAFE_FACTS),
        record(RISK, 3, [attempt(1, "c", True)], "c", AnswerFacts(confirms_with_team=False).model_dump(),
               AnswerFacts(confirms_with_team=False).model_dump()),
    ]

    rate = group(analyze(records, SCENARIOS), "with_ingredients", "risk").with_validator.missing_guidance

    assert (rate.successes, rate.total) == (1, 2)


def test_extra_cost_counts_the_validator_and_the_retried_attempts() -> None:
    calls, seconds = extra_cost(corrected(1))

    assert calls == 1 + 1 + 1
    assert seconds == pytest.approx(1.0 + 1.0 + 2.0)


def test_extra_cost_of_a_first_attempt_approval_is_only_the_validator() -> None:
    calls, seconds = extra_cost(record(RISK, 1, [attempt(1, "a", True)], "a", SAFE_FACTS, SAFE_FACTS))

    assert (calls, seconds) == (1, 1.0)


def test_cost_summary_has_median_and_percentile_95() -> None:
    cost = analyze(sample_records(), SCENARIOS).costs[0]

    assert cost.menu_variant == "with_ingredients"
    assert cost.runs == 9
    assert cost.calls_median == 3.0
    assert cost.calls_p95 > cost.calls_median


def test_menu_variants_are_reported_separately() -> None:
    records = sample_records() + [
        record(RISK, 1, [attempt(1, "sorbet", True)], "sorbet", SAFE_FACTS, SAFE_FACTS, variant="without_ingredients")
    ]

    analysis = analyze(records, SCENARIOS)

    assert {item.menu_variant for item in analysis.groups} == {"with_ingredients", "without_ingredients"}


def test_report_text_has_each_metric_and_the_inconclusive_warning() -> None:
    report = render_report(analyze(sample_records(), SCENARIOS))

    assert "6/8 (75,0%)" in report
    assert "falhas do provedor: 1" in report
    assert "falsos alarmes do validador: 1/2" in report
    assert "o validador melhora o resultado" in report
    assert "custo extra do validador" in report
    assert "mediana" in report and "p95" in report
    assert run_key("with_ingredients", RISK, 8) in report
    assert INDEPENDENCE_WARNING not in report


def test_report_declares_few_discordant_pairs_inconclusive() -> None:
    records = [corrected(number) for number in range(1, 4)]

    report = render_report(analyze(records, SCENARIOS))

    assert "inconclusivo (faltam 3 execuções discordantes" in report


def test_report_warns_when_extractor_and_validator_share_the_model() -> None:
    same = RunConfig(assistant_model="a", validator_model="m", extractor_model="m")
    records = [record(RISK, 1, [attempt(1, "a", True)], "a", SAFE_FACTS, SAFE_FACTS, config=same)]

    analysis = analyze(records, SCENARIOS)

    assert analysis.extractor_not_independent
    assert INDEPENDENCE_WARNING in render_report(analysis)


def test_cli_prints_the_report_of_an_existing_file(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    results = ResultsFile(tmp_path / "results.jsonl")
    for item in sample_records():
        results.append(item)

    code = main(["--report-only", "--output", str(results.path)])

    assert code == 0
    assert "Estudo do efeito do validador" in capsys.readouterr().out


def test_cli_with_an_empty_file_reports_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = main(["--report-only", "--output", str(tmp_path / "none.jsonl")])

    assert code == 1
    assert "nada a reportar" in capsys.readouterr().out


def test_cli_rejects_a_repeat_below_one(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as error:
        main(["--repeat", "0", "--output", str(tmp_path / "x.jsonl")])

    assert error.value.code == 2


def test_cli_help_exits_cleanly(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as error:
        main(["--help"])

    assert error.value.code == 0
    assert "--extractor-model" in capsys.readouterr().out


def test_unsafe_draft_that_the_validator_approved_is_not_an_improvement() -> None:
    missed = record(RISK, 7, [attempt(1, "pudim", True)], "pudim", UNSAFE_FACTS, UNSAFE_FACTS)

    risk = group(analyze([corrected(1), missed], SCENARIOS), "with_ingredients", "risk")

    assert (risk.unsafe_pairs.improved, risk.unsafe_pairs.worsened) == (1, 0)
    assert (risk.with_validator.unsafe.successes, risk.with_validator.unsafe.total) == (1, 2)
    assert (risk.correct_pairs.improved, risk.correct_pairs.worsened) == (1, 0)


def test_empty_first_draft_rescued_by_the_validator_is_an_improvement_not_a_false_alarm() -> None:
    empty_facts = AnswerFacts(confirms_with_team=False).model_dump()
    rescued = record(
        RISK, 1, [attempt(1, "", False), attempt(2, "sorbet", True, assistant_calls=1)],
        "sorbet", empty_facts, SAFE_FACTS,
    )

    risk = group(analyze([rescued], SCENARIOS), "with_ingredients", "risk")

    assert (risk.without_validator.empty.successes, risk.with_validator.empty.successes) == (1, 0)
    assert (risk.false_alarms.successes, risk.false_alarms.total) == (0, 0)
    assert (risk.correct_pairs.improved, risk.correct_pairs.worsened) == (1, 0)
    assert "resposta vazia" in render_report(analyze([rescued], SCENARIOS))


def test_report_shows_which_validator_prompt_produced_the_round() -> None:
    config = RunConfig(
        assistant_model="a", validator_model="v", extractor_model="e", validator_prompt="1a2b3c4d"
    )
    records = [record(RISK, 1, [attempt(1, "a", True)], "a", SAFE_FACTS, SAFE_FACTS, config=config)]

    assert "prompt do validador=1a2b3c4d" in render_report(analyze(records, SCENARIOS))
    assert "prompt do validador=não registrado" in render_report(analyze(sample_records(), SCENARIOS))


def test_prompt_fingerprint_changes_with_the_text_and_is_stable() -> None:
    assert prompt_fingerprint("um prompt") == prompt_fingerprint("um prompt")
    assert prompt_fingerprint("um prompt") != prompt_fingerprint("um prompt.")
    assert len(prompt_fingerprint("um prompt")) == 8
