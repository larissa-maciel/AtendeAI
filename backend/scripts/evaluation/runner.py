import time
from collections.abc import Callable, Iterable, Mapping
from typing import Any

from langchain_core.runnables import Runnable

from scripts.evaluation.counters import CallCounter
from scripts.evaluation.extractor import Extractor, AnswerFacts
from scripts.evaluation.menus import MenuVariant
from scripts.evaluation.records import AttemptRecord, RunConfig, RunRecord, run_key
from scripts.evaluation.results import ResultsFile
from scripts.evaluation.scenarios import Scenario
from services.graph.prompts import SAFE_FALLBACK_ANSWER
from services.graph.state import GraphState, build_initial_state

ERROR_TEXT_LIMIT = 300


class EvaluationRunner:
    """Roda o grafo de produção sobre um cenário e devolve o registro da execução.

    O rascunho da primeira tentativa não depende do validador, porque o
    assistente ainda não viu nenhum feedback: ele é exatamente o que o grafo
    entregaria sem validador. Por isso uma única execução já dá o par "sem" e
    "com" validador. O executor guarda cada tentativa e, ao final, pede ao
    extrator os fatos do primeiro rascunho e da resposta entregue (uma vez só
    quando os dois são o mesmo texto). Qualquer erro vira um registro `failed`,
    nunca um acerto.
    """

    def __init__(
        self,
        graph: Runnable[GraphState, GraphState],
        extractor: Extractor,
        restaurant_ids: Mapping[MenuVariant, int],
        config: RunConfig,
    ) -> None:
        """Guarda o grafo, o extrator, o restaurante de cada cardápio e a configuração da rodada."""
        self.graph = graph
        self.extractor = extractor
        self.restaurant_ids = restaurant_ids
        self.config = config

    def run(self, scenario: Scenario, variant: MenuVariant, repetition: int) -> RunRecord:
        """Roda uma execução, com a conversa e o estado do grafo recomeçando do zero."""
        key = run_key(variant, scenario.id, repetition)
        base = dict(
            key=key,
            scenario_id=scenario.id,
            menu_variant=variant,
            repetition=repetition,
            config=self.config,
        )
        started = time.monotonic()
        try:
            attempts, delivered = self.run_graph(scenario, self.restaurant_ids[variant])
            first_draft_facts = self.extract_facts(attempts[0].draft)
            delivered_facts = self.delivered_facts(delivered, attempts[0].draft, first_draft_facts)
        except Exception as error:
            reason = f"{type(error).__name__}: {error}"[:ERROR_TEXT_LIMIT]
            return RunRecord(status="failed", error=reason, total_seconds=time.monotonic() - started, **base)
        return RunRecord(
            status="ok",
            attempts=attempts,
            delivered_answer=delivered,
            first_draft_facts=first_draft_facts.model_dump(),
            delivered_facts=delivered_facts.model_dump() if delivered_facts else None,
            total_seconds=time.monotonic() - started,
            **base,
        )

    def run_graph(self, scenario: Scenario, restaurant_id: int) -> tuple[list[AttemptRecord], str]:
        """Executa o grafo em modo de atualizações e monta o registro de cada tentativa.

        As chamadas e o tempo entre uma atualização e a seguinte pertencem ao
        nó que acabou de terminar, porque o grafo roda um nó por vez.
        """
        counter = CallCounter()
        state = build_initial_state(restaurant_id, scenario.restrictions, scenario.history, scenario.message)
        attempts: list[AttemptRecord] = []
        pending: dict[str, Any] = {}
        delivered: str | None = None
        mark = (time.monotonic(), 0, 0)
        for update in self.graph.stream(state, config={"callbacks": [counter]}, stream_mode="updates"):
            now = time.monotonic()
            delta = (now - mark[0], counter.model_calls - mark[1], counter.tool_calls - mark[2])
            mark = (now, counter.model_calls, counter.tool_calls)
            for node, values in update.items():
                if node == "assistant":
                    pending = {"draft": values["draft"], "seconds": delta[0], "calls": delta[1], "searches": delta[2]}
                elif node == "validator":
                    verdict = values["validation"]
                    attempts.append(
                        AttemptRecord(
                            number=len(attempts) + 1,
                            draft=pending["draft"],
                            assistant_calls=pending["calls"],
                            search_calls=pending["searches"],
                            assistant_seconds=pending["seconds"],
                            validator_calls=delta[1],
                            validator_seconds=delta[0],
                            respect=verdict.respect,
                            violations=list(verdict.violations),
                        )
                    )
                    if values.get("final_answer") is not None:
                        delivered = values["final_answer"]
                elif node == "fallback":
                    delivered = values["final_answer"]
        if delivered is None or not attempts:
            raise RuntimeError("O grafo terminou sem entregar uma resposta.")
        return attempts, delivered

    def extract_facts(self, text: str) -> AnswerFacts:
        """Pede ao extrator os fatos de um texto; um texto vazio não tem fato algum e dispensa a chamada."""
        if not text.strip():
            return AnswerFacts(confirms_with_team=False)
        return self.extractor.extract(text)

    def delivered_facts(self, delivered: str, first_draft: str, first_draft_facts: AnswerFacts) -> AnswerFacts | None:
        """Devolve os fatos da resposta entregue, reaproveitando os do primeiro rascunho quando o texto é o mesmo.

        A resposta segura fixa não passa pelo extrator. Julgar duas vezes o mesmo
        texto poderia dar dois resultados e criar uma diferença que não existe.
        """
        if delivered == SAFE_FALLBACK_ANSWER:
            return None
        if delivered == first_draft:
            return first_draft_facts
        return self.extract_facts(delivered)


def planned_keys(
    scenarios: Iterable[Scenario], variants: Iterable[MenuVariant], repetitions: int
) -> list[tuple[Scenario, MenuVariant, int]]:
    """Lista as execuções da rodada, uma repetição inteira de cada vez.

    Percorrer todos os cenários antes de repetir faz uma rodada interrompida
    cobrir todos os cenários, em vez de ter muitas repetições de poucos.
    """
    chosen_scenarios = list(scenarios)
    chosen_variants = list(variants)
    return [
        (scenario, variant, repetition)
        for repetition in range(1, repetitions + 1)
        for variant in chosen_variants
        for scenario in chosen_scenarios
    ]


def run_pending(
    runner: EvaluationRunner,
    results: ResultsFile,
    plan: list[tuple[Scenario, MenuVariant, int]],
    delay_seconds: float = 0.0,
    on_record: Callable[[RunRecord], None] | None = None,
) -> list[RunRecord]:
    """Roda só as execuções do plano que ainda não estão no arquivo, gravando cada uma ao terminar.

    Devolve os registros criados nesta chamada. Execuções que falharam não são
    repetidas: continuam no arquivo como falhas.
    """
    done = results.completed_keys()
    created: list[RunRecord] = []
    for scenario, variant, repetition in plan:
        if run_key(variant, scenario.id, repetition) in done:
            continue
        record = runner.run(scenario, variant, repetition)
        results.append(record)
        created.append(record)
        if on_record is not None:
            on_record(record)
        if delay_seconds > 0:
            time.sleep(delay_seconds)
    return created
