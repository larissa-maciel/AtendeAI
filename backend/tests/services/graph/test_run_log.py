import logging
import threading

from services.graph.utils.run_log import (
    EVENT_ATTRIBUTE,
    NO_RUN_ID,
    RUN_ID_ATTRIBUTE,
    GraphEvent,
    current_run_id,
    graph_run,
    log_event,
    log_run_failed,
)


class Unprintable:
    """Valor cuja conversão para texto falha, para simular dado problemático no log."""

    def __str__(self) -> str:
        """Falha sempre."""
        raise RuntimeError("não converte")


def run_ids(records: list[logging.LogRecord]) -> list[str]:
    """Identificadores de execução dos registros, na ordem."""
    return [getattr(record, RUN_ID_ATTRIBUTE) for record in records]


def test_records_inside_a_run_carry_its_identifier(graph_records: list[logging.LogRecord]) -> None:
    with graph_run(restaurant_id=3, user_id=41) as run:
        log_event("node_started", node="assistant", attempt=1)

    assert len(run.run_id) == 8
    assert run_ids(graph_records) == [run.run_id]
    event = getattr(graph_records[0], EVENT_ATTRIBUTE)
    assert event == GraphEvent("node_started", {"node": "assistant", "attempt": 1}, ())


def test_identifier_goes_back_to_dash_after_the_run(graph_records: list[logging.LogRecord]) -> None:
    with graph_run(restaurant_id=3, user_id=41):
        pass
    log_event("node_started", node="assistant", attempt=1)

    assert current_run_id() == NO_RUN_ID
    assert run_ids(graph_records) == [NO_RUN_ID]


def test_nested_runs_restore_the_outer_identifier(graph_records: list[logging.LogRecord]) -> None:
    with graph_run(restaurant_id=1, user_id=1) as outer:
        with graph_run(restaurant_id=2, user_id=2) as inner:
            log_event("search", status="ok")
        log_event("search", status="ok")

    assert inner.run_id != outer.run_id
    assert run_ids(graph_records) == [inner.run_id, outer.run_id]


def test_runs_in_different_threads_do_not_mix(graph_records: list[logging.LogRecord]) -> None:
    seen: dict[str, str] = {}
    ready = threading.Barrier(2)

    def work(name: str) -> None:
        """Abre uma execução, espera a outra thread abrir a dela e registra um evento."""
        with graph_run(restaurant_id=1, user_id=1) as run:
            ready.wait()
            log_event("search", status="ok", thread=name)
            seen[name] = run.run_id

    threads = [threading.Thread(target=work, args=(name,)) for name in ("a", "b")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    by_thread = {getattr(r, EVENT_ATTRIBUTE).fields["thread"]: getattr(r, RUN_ID_ATTRIBUTE) for r in graph_records}
    assert by_thread == seen
    assert seen["a"] != seen["b"]


def test_problematic_block_never_raises(graph_records: list[logging.LogRecord]) -> None:
    log_event("node_finished", blocks=[Unprintable()], node="assistant")

    assert len(graph_records) == 1
    assert getattr(graph_records[0], EVENT_ATTRIBUTE) is None


def test_events_below_the_logger_level_are_skipped(graph_records: list[logging.LogRecord]) -> None:
    log_event("search", level=logging.DEBUG, status="ok")

    assert graph_records == []


def test_run_failed_keeps_only_the_error_type_and_status(graph_records: list[logging.LogRecord]) -> None:
    class RateLimitError(Exception):
        """Erro com status HTTP, como os da Groq."""

        status_code = 429

    try:
        try:
            raise RateLimitError("limite da organização org_123 atingido")
        except RateLimitError as cause:
            raise RuntimeError("indisponível") from cause
    except RuntimeError as error:
        log_run_failed("validator", 1, error)

    record = graph_records[0]
    assert record.levelno == logging.ERROR
    assert getattr(record, EVENT_ATTRIBUTE).fields == {
        "node": "validator",
        "attempt": 1,
        "error": "RateLimitError",
        "status": 429,
    }
    assert "org_123" not in repr(getattr(record, EVENT_ATTRIBUTE))
