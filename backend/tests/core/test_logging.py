import logging
import sys
from collections.abc import Iterator

import pytest

from core.logging import configure_logging


@pytest.fixture
def restore_root_logger() -> Iterator[logging.Logger]:
    """Devolve o logger raiz e, no fim do teste, restaura os handlers e o nível que ele tinha."""
    root = logging.getLogger()
    handlers, level = list(root.handlers), root.level
    yield root
    root.handlers[:] = handlers
    root.setLevel(level)


def test_root_logger_writes_only_to_standard_output(restore_root_logger: logging.Logger) -> None:
    configure_logging("INFO")

    handlers = restore_root_logger.handlers
    assert len(handlers) == 1
    assert type(handlers[0]) is logging.StreamHandler
    assert handlers[0].stream is sys.stdout


def test_level_above_info_hides_graph_info_records(restore_root_logger: logging.Logger) -> None:
    configure_logging("WARNING")

    assert not logging.getLogger("atendeai.graph").isEnabledFor(logging.INFO)
    assert logging.getLogger("atendeai.graph").isEnabledFor(logging.ERROR)


def test_other_modules_use_the_default_format(restore_root_logger: logging.Logger) -> None:
    configure_logging("INFO")
    record = logging.LogRecord(
        "services.ingestion.menu_ingestion", logging.INFO, __file__, 1, "Menu saved.", None, None
    )

    line = restore_root_logger.handlers[0].format(record)

    assert line.endswith(" INFO services.ingestion.menu_ingestion Menu saved.")
