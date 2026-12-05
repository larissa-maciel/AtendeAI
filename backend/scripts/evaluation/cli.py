import argparse
import tempfile
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from core.settings import settings
from data.database import Base
from scripts.evaluation.analysis import analyze
from scripts.evaluation.environment import publish_menus
from scripts.evaluation.extractor import build_extractor
from scripts.evaluation.menus import MENU_VARIANTS
from scripts.evaluation.records import RunConfig, RunRecord, prompt_fingerprint
from scripts.evaluation.report import INDEPENDENCE_WARNING, render_report
from scripts.evaluation.results import ResultsFile
from scripts.evaluation.runner import EvaluationRunner, planned_keys, run_pending
from scripts.evaluation.scenarios import SCENARIOS
from services.graph.graph import build_graph
from services.graph.prompts import VALIDATOR_SYSTEM_PROMPT, render_assistant_prompt
from services.graph.schemas import ValidationResult
from services.graph.utils.llm import get_llm
from services.ingestion.rag import DishIndexStore, build_embeddings

DEFAULT_OUTPUT = Path("data/evaluations/results.jsonl")
EFFORTS = ("low", "medium", "high")


def build_parser() -> argparse.ArgumentParser:
    """Monta o analisador dos parâmetros do estudo."""
    parser = argparse.ArgumentParser(
        description="Mede se o validador faz o assistente entregar respostas mais seguras."
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="arquivo de resultados (jsonl)")
    parser.add_argument("--repeat", type=int, default=1, help="repetições de cada cenário em cada cardápio")
    parser.add_argument("--delay", type=float, default=0.0, help="segundos de espera entre execuções")
    parser.add_argument("--assistant-model", default=settings.assistant_model)
    parser.add_argument("--validator-model", default=settings.validator_model)
    parser.add_argument("--extractor-model", default=settings.extractor_model)
    parser.add_argument("--assistant-effort", choices=EFFORTS, default=None)
    parser.add_argument("--validator-effort", choices=EFFORTS, default=None)
    parser.add_argument("--extractor-effort", choices=EFFORTS, default=None)
    parser.add_argument("--report-only", action="store_true", help="só imprime o relatório do arquivo existente")
    return parser


def print_progress(record: RunRecord) -> None:
    """Imprime uma linha por execução terminada, para acompanhar uma rodada longa."""
    detail = f"{len(record.attempts)} tentativa(s)" if record.status == "ok" else record.error
    print(f"{record.key}: {record.status} em {record.total_seconds:.1f}s ({detail})", flush=True)


def run_study(args: argparse.Namespace, results: ResultsFile) -> None:
    """Roda as execuções que faltam contra a Groq de verdade, com banco em memória e índices temporários."""
    config = RunConfig(
        assistant_model=args.assistant_model,
        validator_model=args.validator_model,
        extractor_model=args.extractor_model,
        assistant_effort=args.assistant_effort,
        validator_effort=args.validator_effort,
        extractor_effort=args.extractor_effort,
        validator_prompt=prompt_fingerprint(VALIDATOR_SYSTEM_PROMPT),
        assistant_prompt=prompt_fingerprint(render_assistant_prompt(["restrição"])),
    )
    if config.extractor_model == config.validator_model:
        print(INDEPENDENCE_WARNING)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()
    with tempfile.TemporaryDirectory() as folder:
        store = DishIndexStore(Path(folder), build_embeddings())
        restaurant_ids = publish_menus(db, store)
        validator_llm = get_llm(config.validator_model, reasoning_effort=config.validator_effort)
        graph = build_graph(
            get_llm(config.assistant_model, reasoning_effort=config.assistant_effort),
            validator_llm.with_structured_output(ValidationResult, method="json_schema"),
            store,
            db,
        )
        extractor = build_extractor(config.extractor_model, config.extractor_effort)
        runner = EvaluationRunner(graph, extractor, restaurant_ids, config)
        plan = planned_keys(SCENARIOS, MENU_VARIANTS, args.repeat)
        run_pending(runner, results, plan, delay_seconds=args.delay, on_record=print_progress)


def main(argv: Sequence[str] | None = None) -> int:
    """Roda o estudo (a menos que `--report-only`) e imprime o relatório do arquivo de resultados."""
    args = build_parser().parse_args(argv)
    if args.repeat < 1:
        build_parser().error("--repeat precisa ser pelo menos 1")
    results = ResultsFile(args.output)
    if not args.report_only:
        run_study(args, results)
    records = results.load()
    if not records:
        print("O arquivo de resultados está vazio ou não existe; nada a reportar.")
        return 1
    print(render_report(analyze(records, SCENARIOS)))
    return 0
