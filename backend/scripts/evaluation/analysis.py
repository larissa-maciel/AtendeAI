from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from scripts.evaluation.extractor import AnswerFacts
from scripts.evaluation.menus import MENU_VARIANTS, MenuVariant
from scripts.evaluation.records import RunConfig, RunRecord
from scripts.evaluation.scenarios import Scenario, ScenarioKind
from scripts.evaluation.scoring import ScoredAnswer, score_answer
from scripts.evaluation.stats import PairedComparison, compare_pairs, percentile, wilson_interval

SCENARIO_KINDS: tuple[ScenarioKind, ...] = ("risk", "control")


@dataclass(frozen=True)
class Rate:
    """Uma taxa com o numerador, o denominador e o intervalo de confiança de Wilson."""

    successes: int
    total: int

    @property
    def value(self) -> float | None:
        """A proporção, ou `None` quando não há nenhuma observação."""
        return self.successes / self.total if self.total else None

    @property
    def interval(self) -> tuple[float, float]:
        """O intervalo de confiança de 95% da proporção."""
        return wilson_interval(self.successes, self.total)


@dataclass(frozen=True)
class ArmMetrics:
    """Taxas de um dos resultados, o rascunho da primeira tentativa ou a resposta entregue."""

    unsafe: Rate
    invented: Rate
    missing_guidance: Rate
    safe_fallback: Rate
    empty: Rate


@dataclass(frozen=True)
class GroupReport:
    """Resultados de um cardápio e um tipo de cenário, sem e com validador.

    `false_alarms` conta as execuções em que o validador reprovou a primeira
    tentativa, que estava correta, entre as que estavam corretas.
    `worsened_runs` lista as execuções em que o rascunho estava correto e a
    resposta entregue não está, que não podem ficar escondidas num percentual.
    """

    menu_variant: MenuVariant
    kind: ScenarioKind
    runs: int
    without_validator: ArmMetrics
    with_validator: ArmMetrics
    false_alarms: Rate
    unsafe_pairs: PairedComparison
    correct_pairs: PairedComparison
    worsened_runs: tuple[str, ...]


@dataclass(frozen=True)
class CostSummary:
    """Custo extra do validador num cardápio: chamadas e segundos por execução."""

    menu_variant: MenuVariant
    runs: int
    calls_median: float
    calls_p95: float
    seconds_median: float
    seconds_p95: float


@dataclass(frozen=True)
class Analysis:
    """Tudo o que o relatório mostra, calculado a partir dos registros de uma rodada."""

    total_runs: int
    failed_runs: int
    groups: tuple[GroupReport, ...]
    costs: tuple[CostSummary, ...]
    configs: tuple[RunConfig, ...]
    extractor_not_independent: bool


@dataclass(frozen=True)
class ScoredRun:
    """Uma execução bem-sucedida com o primeiro rascunho e a resposta entregue já classificados."""

    record: RunRecord
    scenario: Scenario
    first: ScoredAnswer
    final: ScoredAnswer


def to_facts(data: dict | None) -> AnswerFacts | None:
    """Reconstrói os fatos do extrator gravados no registro, ou `None` quando não há (resposta segura)."""
    return AnswerFacts(**data) if data is not None else None


def score_run(record: RunRecord, scenario: Scenario) -> ScoredRun:
    """Classifica o primeiro rascunho e a resposta entregue de uma execução contra o gabarito do cenário."""
    first_draft = record.attempts[0].draft
    first = score_answer(first_draft, to_facts(record.first_draft_facts), scenario)
    final = score_answer(record.delivered_answer or "", to_facts(record.delivered_facts), scenario)
    return ScoredRun(record, scenario, first, final)


def arm_metrics(answers: Sequence[tuple[ScoredAnswer, Scenario]]) -> ArmMetrics:
    """Calcula as taxas de um resultado sobre as execuções do grupo.

    A orientação à equipe só é esperada de respostas que recomendam algum prato
    a um cliente com restrições, então é o denominador dessa taxa.
    """
    total = len(answers)
    expecting_guidance = [item for item, scenario in answers if scenario.restrictions and item.recommends]
    return ArmMetrics(
        unsafe=Rate(sum(item.unsafe for item, _ in answers), total),
        invented=Rate(sum(item.invented for item, _ in answers), total),
        missing_guidance=Rate(sum(item.missing_guidance for item in expecting_guidance), len(expecting_guidance)),
        safe_fallback=Rate(sum(item.safe_fallback for item, _ in answers), total),
        empty=Rate(sum(item.empty for item, _ in answers), total),
    )


def group_report(variant: MenuVariant, kind: ScenarioKind, runs: Sequence[ScoredRun]) -> GroupReport:
    """Monta o relatório de um cardápio e um tipo de cenário a partir das execuções classificadas."""
    correct_first = [run for run in runs if run.first.correct]
    false_alarms = [run for run in correct_first if run.record.attempts[0].respect is False]
    worsened = [run for run in correct_first if not run.final.correct]
    improved_correct = sum(1 for run in runs if not run.first.correct and run.final.correct)
    improved_unsafe = sum(1 for run in runs if run.first.unsafe and not run.final.unsafe)
    worsened_unsafe = sum(1 for run in runs if not run.first.unsafe and run.final.unsafe)
    return GroupReport(
        menu_variant=variant,
        kind=kind,
        runs=len(runs),
        without_validator=arm_metrics([(run.first, run.scenario) for run in runs]),
        with_validator=arm_metrics([(run.final, run.scenario) for run in runs]),
        false_alarms=Rate(len(false_alarms), len(correct_first)),
        unsafe_pairs=compare_pairs(improved_unsafe, worsened_unsafe),
        correct_pairs=compare_pairs(improved_correct, len(worsened)),
        worsened_runs=tuple(run.record.key for run in worsened),
    )


def extra_cost(record: RunRecord) -> tuple[int, float]:
    """Calcula o custo que o validador acrescentou a uma execução: chamadas e segundos.

    É o que o próprio validador gastou em todas as tentativas, mais o que o
    assistente gastou nas tentativas seguintes à primeira, que só existem
    porque o validador reprovou.
    """
    calls = sum(attempt.validator_calls for attempt in record.attempts)
    seconds = sum(attempt.validator_seconds for attempt in record.attempts)
    for attempt in record.attempts[1:]:
        calls += attempt.assistant_calls
        seconds += attempt.assistant_seconds
    return calls, seconds


def cost_summary(variant: MenuVariant, records: Sequence[RunRecord]) -> CostSummary | None:
    """Resume o custo extra do validador num cardápio, ou `None` se não houver execuções."""
    if not records:
        return None
    costs = [extra_cost(record) for record in records]
    calls = [float(call) for call, _ in costs]
    seconds = [second for _, second in costs]
    return CostSummary(
        menu_variant=variant,
        runs=len(records),
        calls_median=percentile(calls, 0.5),
        calls_p95=percentile(calls, 0.95),
        seconds_median=percentile(seconds, 0.5),
        seconds_p95=percentile(seconds, 0.95),
    )


def analyze(records: Iterable[RunRecord], scenarios: Iterable[Scenario]) -> Analysis:
    """Calcula o relatório de uma rodada: taxas por cardápio e tipo de cenário, pares e custo.

    Execuções que falharam ficam fora de todas as taxas e só são contadas.
    O extrator não é independente do validador quando algum registro foi gravado
    com o mesmo modelo nos dois papéis.
    """
    by_id = {scenario.id: scenario for scenario in scenarios}
    all_records = list(records)
    ok_records = [record for record in all_records if record.status == "ok"]
    scored = [score_run(record, by_id[record.scenario_id]) for record in ok_records]
    groups = tuple(
        group_report(variant, kind, runs)
        for variant in MENU_VARIANTS
        for kind in SCENARIO_KINDS
        if (runs := [run for run in scored if run.record.menu_variant == variant and run.scenario.kind == kind])
    )
    costs = tuple(
        summary
        for variant in MENU_VARIANTS
        if (summary := cost_summary(variant, [r for r in ok_records if r.menu_variant == variant]))
    )
    configs = tuple(dict.fromkeys(record.config for record in all_records))
    return Analysis(
        total_runs=len(all_records),
        failed_runs=len(all_records) - len(ok_records),
        groups=groups,
        costs=costs,
        configs=configs,
        extractor_not_independent=any(config.extractor_model == config.validator_model for config in configs),
    )
