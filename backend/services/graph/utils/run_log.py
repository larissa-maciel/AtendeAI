import logging
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

GRAPH_LOGGER_NAME = "atendeai.graph"
RUN_ID_LENGTH = 8
NO_RUN_ID = "-"
RUN_ID_ATTRIBUTE = "graph_run_id"
EVENT_ATTRIBUTE = "graph_event"

graph_logger = logging.getLogger(GRAPH_LOGGER_NAME)


@dataclass(frozen=True)
class GraphRun:
    """Execução do grafo em andamento, aberta para uma mensagem do cliente.

    `run_id` é o identificador que começa toda linha da trilha. Oito caracteres
    hexadecimais dão 4 bilhões de combinações: curto para ler e filtrar, sem
    repetição na prática dentro de uma janela de logs. O vínculo definitivo com
    o banco fica nos ids da conversa e da mensagem, registrados no fechamento.
    """

    run_id: str
    restaurant_id: int
    user_id: int


@dataclass(frozen=True)
class GraphEvent:
    """Dados de um evento da trilha: o nome, os campos e os blocos de conteúdo (rascunho, violações, pratos)."""

    name: str
    fields: Mapping[str, object] = field(default_factory=dict)
    blocks: tuple[str, ...] = ()


current_run: ContextVar[GraphRun | None] = ContextVar("current_graph_run", default=None)


@contextmanager
def graph_run(restaurant_id: int, user_id: int) -> Iterator[GraphRun]:
    """Abre o contexto de uma execução do grafo e restaura o anterior ao sair.

    O contexto fica numa `ContextVar`, e não no estado do grafo, porque as
    buscas pedidas em paralelo rodam em threads do executor do LangChain, que
    executa cada tarefa com uma cópia do contexto: o identificador chega a
    elas sem que os nós e a tool precisem recebê-lo.
    """
    run = GraphRun(uuid4().hex[:RUN_ID_LENGTH], restaurant_id, user_id)
    token = current_run.set(run)
    try:
        yield run
    finally:
        current_run.reset(token)


def current_run_id() -> str:
    """Identificador da execução em andamento, ou `-` fora de uma execução (scripts e testes)."""
    run = current_run.get()
    return run.run_id if run is not None else NO_RUN_ID


def log_event(event: str, *, level: int = logging.INFO, blocks: Sequence[object] = (), **fields: object) -> None:
    """Registra um evento da execução em andamento no logger do grafo, com os dados estruturados.

    O registro leva o identificador da execução e o `GraphEvent` em `extra`; o
    texto da trilha é montado depois, pelo formatter do handler. Assim, os
    pontos que emitem eventos não dependem do formato de saída.

    Nunca levanta exceção: o log não pode mudar a resposta entregue ao cliente.
    Se os dados não puderem ser preparados, sai só um registro marcado como
    descartado, que vira uma linha mínima na trilha.
    """
    if not graph_logger.isEnabledFor(level):
        return
    try:
        graph_event = GraphEvent(event, dict(fields), tuple(str(block) for block in blocks))
    except Exception:
        graph_event = None
    try:
        graph_logger.log(level, event, extra={RUN_ID_ATTRIBUTE: current_run_id(), EVENT_ATTRIBUTE: graph_event})
    except Exception:
        return


def log_run_finished(
    final_state: Mapping[str, Any], seconds: float, conversation_id: int, message_id: int
) -> None:
    """Registra o fechamento da execução, depois que a troca foi gravada.

    A execução é `approved` quando o último veredito aprovou o rascunho, e
    `fallback` quando a resposta segura foi entregue. Cada tentativa depois da
    primeira é um retorno ao assistente, inclusive na resposta segura, em que a
    terceira reprovação não volta ao assistente.
    """
    validation = final_state.get("validation")
    attempts = int(final_state.get("attempt", 0))
    log_event(
        "run_finished",
        outcome="approved" if validation is not None and validation.respect else "fallback",
        attempts=attempts,
        returns=max(attempts - 1, 0),
        seconds=seconds,
        conversation=conversation_id,
        message=message_id,
    )


def log_run_failed(node: str, attempt: int, error: BaseException) -> None:
    """Registra a falha do provedor de LLM no nó em que ela aconteceu, em nível `ERROR`.

    Registra só o tipo do erro original e o status HTTP, quando houver: a
    mensagem devolvida pela Groq pode trazer identificadores da conta.
    """
    cause = error.__cause__ or error
    log_event(
        "run_failed",
        level=logging.ERROR,
        node=node,
        attempt=attempt,
        error=type(cause).__name__,
        status=getattr(cause, "status_code", None),
    )
