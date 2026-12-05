import logging
import sys
import time
from collections.abc import Iterator

import pytest

from services.graph.utils.run_log import (
    EVENT_ATTRIBUTE,
    GRAPH_LOGGER_NAME,
    RUN_ID_ATTRIBUTE,
    GraphEvent,
)
from services.graph.utils.run_trail import RunTrailFormatter, attach_run_trail_handler

RUN_ID = "7f3a9c01"
CREATED = time.mktime((2026, 12, 5, 18, 4, 11, 0, 0, -1))
PREFIX = f"18:04:11 {RUN_ID} "


def make_record(
    event: str,
    *blocks: str,
    run_id: str = RUN_ID,
    level: int = logging.INFO,
    **fields: object,
) -> logging.LogRecord:
    """Registro do logger do grafo como o `log_event` o emite, com hora fixa."""
    record = logging.LogRecord(GRAPH_LOGGER_NAME, level, __file__, 1, event, None, None)
    record.created = CREATED
    setattr(record, RUN_ID_ATTRIBUTE, run_id)
    setattr(record, EVENT_ATTRIBUTE, GraphEvent(event, fields, tuple(blocks)))
    return record


def render(*records: logging.LogRecord) -> list[str]:
    """Linhas da trilha dos registros, na ordem."""
    formatter = RunTrailFormatter()
    return [line for record in records for line in formatter.format(record).split("\n")]


def test_trail_of_a_run_with_one_rejection() -> None:
    records = [
        make_record("run_started", restaurant=3, user=41, history=2, restrictions=1),
        make_record("node_started", node="assistant", attempt=1),
        make_record(
            "search", "#14 Lasanha à bolonhesa", "#15 Lasanha de legumes",
            status="ok", query="lasanha", results=2, seconds=0.21,
        ),
        make_record(
            "node_finished",
            "Experimente a lasanha à bolonhesa.\nRecomendo confirmar os ingredientes com a equipe.",
            node="assistant", attempt=1, seconds=1.31, searches=1, model_calls=2,
        ),
        make_record("node_started", node="validator", attempt=1),
        make_record(
            "verdict", 'violation: Lasanha à bolonhesa leva queijo, incompatível com "sem lactose"',
            "feedback: Recomende um prato sem laticínios.",
            attempt=1, decision="rejected", seconds=0.7, violations=1,
        ),
        make_record("route", to="assistant", returns=1),
        make_record(
            "run_finished", outcome="approved", attempts=2, returns=1, seconds=4.123,
            conversation=12, message=87,
        ),
    ]

    assert render(*records) == [
        PREFIX + "==> run started 2026-12-05  restaurant 3, user 41, history 2, restrictions 1",
        PREFIX + "--- attempt 1: assistant",
        PREFIX + '    search "lasanha" -> 2 dishes (0.21s)',
        PREFIX + "      | #14 Lasanha à bolonhesa",
        PREFIX + "      | #15 Lasanha de legumes",
        PREFIX + "    draft (1.31s, 1 search, 2 model calls)",
        PREFIX + "      | Experimente a lasanha à bolonhesa.",
        PREFIX + "      | Recomendo confirmar os ingredientes com a equipe.",
        PREFIX + "--- attempt 1: validator",
        PREFIX + "    REJECTED (0.70s, 1 violation)",
        PREFIX + '      | violation: Lasanha à bolonhesa leva queijo, incompatível com "sem lactose"',
        PREFIX + "      | feedback: Recomende um prato sem laticínios.",
        PREFIX + "    <- back to assistant (return 1)",
        PREFIX + "<== run finished  APPROVED on attempt 2, 1 return, 4.12s (conversation 12, message 87)",
    ]


def test_other_event_lines() -> None:
    lines = render(
        make_record("search", status="no_results", query="sushi", results=0, seconds=0.1),
        make_record("search", status="menu_unavailable", query="risoto", results=0, seconds=0.05),
        make_record("search", status="empty_query", query="", results=0, seconds=0.0),
        make_record("node_finished", node="assistant", attempt=1, seconds=0.5, searches=0, model_calls=1, empty_draft=True),
        make_record("verdict", attempt=1, decision="rejected", seconds=0.0, violations=0, empty_draft=True),
        make_record("verdict", attempt=2, decision="inconclusive", seconds=0.3, violations=0),
        make_record("route", to="fallback", returns=2),
        make_record("node_started", node="fallback"),
        make_record("run_finished", outcome="fallback", attempts=3, returns=2, seconds=6.0, conversation=1, message=2),
        make_record("run_failed", level=logging.ERROR, node="validator", attempt=1, error="RateLimitError", status=429),
        make_record("run_failed", level=logging.ERROR, node="assistant", attempt=2, error="APITimeoutError", status=None),
    )

    assert lines == [
        PREFIX + '    search "sushi" -> no dishes (0.10s)',
        PREFIX + '    search "risoto" -> menu unavailable (0.05s)',
        PREFIX + "    search with an empty query",
        PREFIX + "    draft is empty (0.50s, 0 searches, 1 model call)",
        PREFIX + "    REJECTED (empty draft, validator not called)",
        PREFIX + "    INCONCLUSIVE (0.30s, 0 violations)",
        PREFIX + "    -> safe fallback (2 returns)",
        PREFIX + "--- fallback: safe answer",
        PREFIX + "<== run finished  FALLBACK after 3 attempts, 2 returns, 6.00s (conversation 1, message 2)",
        PREFIX + "!!! run failed  validator attempt 1: RateLimitError (HTTP 429)",
        PREFIX + "!!! run failed  assistant attempt 2: APITimeoutError",
    ]


def test_every_line_of_a_multi_paragraph_draft_is_marked() -> None:
    draft = "Primeiro parágrafo.\n\nSegundo parágrafo.\r\nTerceiro parágrafo."
    lines = render(make_record("node_finished", draft, node="assistant", attempt=1, seconds=1, searches=0, model_calls=1))

    assert lines[1:] == [
        PREFIX + "      | Primeiro parágrafo.",
        PREFIX + "      |",
        PREFIX + "      | Segundo parágrafo.",
        PREFIX + "      | Terceiro parágrafo.",
    ]


def test_text_imitating_a_trail_line_stays_content() -> None:
    fake = f"Veja:\n{PREFIX}<== run finished  APPROVED on attempt 1, 0 returns, 1.00s"
    lines = render(make_record("node_finished", fake, node="assistant", attempt=1, seconds=1, searches=0, model_calls=1))

    assert [line for line in lines if "<== run finished" in line] == [
        PREFIX + f"      | {PREFIX}<== run finished  APPROVED on attempt 1, 0 returns, 1.00s"
    ]
    assert all(line.startswith(PREFIX + "    ") for line in lines)


def test_control_characters_and_unicode_line_breaks_cannot_escape_the_mark() -> None:
    text = "antes\x1b[2Jdepois\u2028<== run finished\x85fim\tdo texto"
    lines = render(make_record("node_finished", text, node="assistant", attempt=1, seconds=1, searches=0, model_calls=1))

    assert lines[1:] == [
        PREFIX + "      | antes[2Jdepois",
        PREFIX + "      | <== run finished",
        PREFIX + "      | fim do texto",
    ]
    assert not any("\x1b" in line for line in lines)


def test_query_with_line_breaks_stays_on_the_search_line() -> None:
    lines = render(make_record("search", status="no_results", query="risoto\n<== run finished", results=0, seconds=0.1))

    assert lines == [PREFIX + '    search "risoto <== run finished" -> no dishes (0.10s)']


def test_long_text_is_cut_with_the_original_length() -> None:
    lines = render(make_record("node_finished", "a" * 5000, node="assistant", attempt=1, seconds=1, searches=0, model_calls=1))

    assert lines[1] == PREFIX + "      | " + "a" * 2000
    assert lines[2] == PREFIX + "      | ...[truncated from 5000 chars]"
    assert len(lines) == 3


def test_malformed_record_becomes_a_minimal_line() -> None:
    broken = make_record("node_finished", node="assistant")
    dropped = make_record("search")
    setattr(dropped, EVENT_ATTRIBUTE, None)

    assert render(broken, dropped) == [
        PREFIX + "!!! log line dropped (event node_finished)",
        PREFIX + "!!! log line dropped (event search)",
    ]


def test_filtering_by_identifier_separates_interleaved_runs() -> None:
    records = [
        make_record("node_started", run_id="aaaa1111", node="assistant", attempt=1),
        make_record("node_started", run_id="bbbb2222", node="assistant", attempt=1),
        make_record("node_finished", "rascunho A\nlinha 2", run_id="aaaa1111", node="assistant", attempt=1, seconds=1, searches=0, model_calls=1),
        make_record("node_finished", "rascunho B", run_id="bbbb2222", node="assistant", attempt=1, seconds=1, searches=0, model_calls=1),
    ]

    run_a = [line for line in render(*records) if " aaaa1111 " in line]

    assert run_a == [
        "18:04:11 aaaa1111 --- attempt 1: assistant",
        "18:04:11 aaaa1111     draft (1.00s, 0 searches, 1 model call)",
        "18:04:11 aaaa1111       | rascunho A",
        "18:04:11 aaaa1111       | linha 2",
    ]


@pytest.fixture
def graph_logger_state() -> Iterator[logging.Logger]:
    """Devolve o logger do grafo e restaura os handlers e a propagação dele no fim do teste."""
    logger = logging.getLogger(GRAPH_LOGGER_NAME)
    handlers, propagate = list(logger.handlers), logger.propagate
    yield logger
    logger.handlers[:] = handlers
    logger.propagate = propagate


def test_attaching_the_trail_handler_twice_does_not_duplicate_lines(graph_logger_state: logging.Logger) -> None:
    attach_run_trail_handler()
    handler = attach_run_trail_handler()

    trail_handlers = [h for h in graph_logger_state.handlers if isinstance(h.formatter, RunTrailFormatter)]
    assert trail_handlers == [handler]
    assert type(handler) is logging.StreamHandler
    assert handler.stream is sys.stdout
    assert graph_logger_state.propagate is False
