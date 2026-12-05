import logging
import re
import sys
import time
import unicodedata
from collections.abc import Callable, Mapping

from services.graph.utils.run_log import (
    EVENT_ATTRIBUTE,
    GRAPH_LOGGER_NAME,
    NO_RUN_ID,
    RUN_ID_ATTRIBUTE,
    GraphEvent,
)

MAX_TEXT_LENGTH = 2000
STEP_INDENT = "    "
CONTENT_PREFIX = "      | "
LINE_BREAKS = re.compile("\r\n|[\r\n\x85\u2028\u2029]")

Fields = Mapping[str, object]


def strip_controls(text: str) -> str:
    """Remove os caracteres de controle de uma linha, trocando a tabulação por espaço.

    Sem isso, uma sequência ANSI vinda do texto do modelo (como `ESC[2J`)
    limparia ou recoloriria o terminal de quem lê o log.
    """
    return "".join(" " if char == "\t" else char for char in text if char == "\t" or unicodedata.category(char) != "Cc")


def truncate(text: str) -> tuple[str, int | None]:
    """Corta o texto no limite de tamanho e devolve também o tamanho original, quando houve corte."""
    if len(text) <= MAX_TEXT_LENGTH:
        return text, None
    return text[:MAX_TEXT_LENGTH], len(text)


def truncation_mark(original_length: int) -> str:
    """Marca que indica onde o texto foi cortado e o tamanho que ele tinha."""
    return f"...[truncated from {original_length} chars]"


def inline(value: object) -> str:
    """Texto seguro para entrar no meio de uma linha da trilha: sem quebras, sem controles e com o limite de tamanho."""
    text, original_length = truncate(str(value))
    text = strip_controls(" ".join(LINE_BREAKS.split(text)))
    return text + truncation_mark(original_length) if original_length else text


def content_lines(text: str) -> list[str]:
    """Linhas de um bloco de conteúdo, cada uma recuada e marcada com `|`, preservando as quebras do texto.

    Toda quebra de linha que o texto possa ter (inclusive `\\u2028` e `\\u0085`)
    vira uma linha nova com a marca: nenhum texto consegue produzir uma linha
    que pareça um evento da trilha.
    """
    text, original_length = truncate(text)
    lines = [(CONTENT_PREFIX + strip_controls(line)).rstrip() for line in LINE_BREAKS.split(text)]
    if original_length:
        lines.append(CONTENT_PREFIX + truncation_mark(original_length))
    return lines


def plural(count: object, singular: str, plural_form: str | None = None) -> str:
    """Quantidade seguida da palavra no singular ou no plural."""
    word = singular if count == 1 else plural_form or f"{singular}s"
    return f"{inline(count)} {word}"


def seconds(fields: Fields) -> str:
    """Tempo do campo `seconds`, com duas casas."""
    return f"{float(fields['seconds']):.2f}s"


def render_run_started(fields: Fields, record: logging.LogRecord) -> str:
    """Abertura da execução, com a data e os ids internos."""
    date = time.strftime("%Y-%m-%d", time.localtime(record.created))
    return (
        f"==> run started {date}  restaurant {inline(fields['restaurant'])}, user {inline(fields['user'])}, "
        f"history {inline(fields['history'])}, restrictions {inline(fields['restrictions'])}"
    )


def render_node_started(fields: Fields, record: logging.LogRecord) -> str:
    """Agente que começou a trabalhar, com a tentativa."""
    if fields["node"] == "fallback":
        return "--- fallback: safe answer"
    return f"--- attempt {inline(fields['attempt'])}: {inline(fields['node'])}"


def render_node_finished(fields: Fields, record: logging.LogRecord) -> str:
    """Fim da tentativa do assistente; o rascunho vem no bloco de conteúdo."""
    counts = f"{seconds(fields)}, {plural(fields['searches'], 'search', 'searches')}, {plural(fields['model_calls'], 'model call')}"
    if fields.get("empty_draft"):
        return f"{STEP_INDENT}draft is empty ({counts})"
    return f"{STEP_INDENT}draft ({counts})"


def render_search(fields: Fields, record: logging.LogRecord) -> str:
    """Busca no cardápio; os pratos devolvidos vêm no bloco de conteúdo."""
    status = fields["status"]
    if status == "empty_query":
        return f"{STEP_INDENT}search with an empty query"
    query = f'{STEP_INDENT}search "{inline(fields["query"])}"'
    if status == "menu_unavailable":
        return f"{query} -> menu unavailable ({seconds(fields)})"
    if status == "no_results":
        return f"{query} -> no dishes ({seconds(fields)})"
    return f"{query} -> {plural(fields['results'], 'dish', 'dishes')} ({seconds(fields)})"


def render_verdict(fields: Fields, record: logging.LogRecord) -> str:
    """Veredito do validador; violações e feedback vêm no bloco de conteúdo."""
    if fields.get("empty_draft"):
        return f"{STEP_INDENT}REJECTED (empty draft, validator not called)"
    decision = inline(fields["decision"]).upper()
    return f"{STEP_INDENT}{decision} ({seconds(fields)}, {plural(fields['violations'], 'violation')})"


def render_route(fields: Fields, record: logging.LogRecord) -> str:
    """Destino depois de uma reprovação: de volta ao assistente ou para a resposta segura."""
    if fields["to"] == "fallback":
        return f"{STEP_INDENT}-> safe fallback ({plural(fields['returns'], 'return')})"
    return f"{STEP_INDENT}<- back to assistant (return {inline(fields['returns'])})"


def render_run_finished(fields: Fields, record: logging.LogRecord) -> str:
    """Fechamento da execução, com o resultado e os ids gravados."""
    saved = f"(conversation {inline(fields['conversation'])}, message {inline(fields['message'])})"
    returns = plural(fields["returns"], "return")
    if fields["outcome"] == "approved":
        return f"<== run finished  APPROVED on attempt {inline(fields['attempts'])}, {returns}, {seconds(fields)} {saved}"
    return f"<== run finished  FALLBACK after {plural(fields['attempts'], 'attempt')}, {returns}, {seconds(fields)} {saved}"


def render_run_failed(fields: Fields, record: logging.LogRecord) -> str:
    """Falha do provedor de LLM, com o agente, a tentativa, o tipo do erro e o status HTTP."""
    status = f" (HTTP {inline(fields['status'])})" if fields.get("status") else ""
    return f"!!! run failed  {inline(fields['node'])} attempt {inline(fields['attempt'])}: {inline(fields['error'])}{status}"


RENDERERS: dict[str, Callable[[Fields, logging.LogRecord], str]] = {
    "run_started": render_run_started,
    "node_started": render_node_started,
    "node_finished": render_node_finished,
    "search": render_search,
    "verdict": render_verdict,
    "route": render_route,
    "run_finished": render_run_finished,
    "run_failed": render_run_failed,
}


class RunTrailFormatter(logging.Formatter):
    """Monta a trilha legível de uma execução do grafo a partir dos dados estruturados de cada evento.

    Toda linha começa com a hora e o identificador da execução, inclusive as
    de conteúdo: filtrar pelo identificador mostra só aquela execução, mesmo
    com várias intercaladas. Os marcadores (`==>`, `<==`, `---`, `<-`, `->`,
    `!!!`) e o recuo mostram onde começa cada tentativa e qual agente está
    trabalhando, e o conteúdo dos agentes vem em blocos marcados com `|`.

    Uma falha ao montar a trilha nunca sobe: vira uma linha mínima dizendo que
    o evento foi descartado.
    """

    def __init__(self) -> None:
        """Usa só a hora no prefixo; a data aparece na abertura da execução."""
        super().__init__(datefmt="%H:%M:%S")

    def format(self, record: logging.LogRecord) -> str:
        """Devolve as linhas do evento, todas com o prefixo de hora e identificador."""
        prefix = f"{self.formatTime(record, self.datefmt)} {inline(getattr(record, RUN_ID_ATTRIBUTE, NO_RUN_ID))}"
        try:
            lines = self.render(record)
        except Exception:
            lines = [f"!!! log line dropped (event {inline(record.msg)})"]
        return "\n".join(f"{prefix} {line}" for line in lines)

    def render(self, record: logging.LogRecord) -> list[str]:
        """Linhas do evento sem o prefixo: o cabeçalho e, quando houver, o bloco de conteúdo."""
        event = getattr(record, EVENT_ATTRIBUTE, None)
        if not isinstance(event, GraphEvent):
            raise ValueError("record has no graph event")
        renderer = RENDERERS.get(event.name)
        header = renderer(event.fields, record) if renderer else f"{inline(event.name)} {inline(dict(event.fields))}"
        lines = [header]
        for block in event.blocks:
            lines.extend(content_lines(block))
        return lines


def attach_run_trail_handler() -> logging.Handler:
    """Liga ao logger do grafo um handler próprio na saída padrão, com o formatter da trilha.

    O logger deixa de propagar para o raiz, para a trilha não sair também no
    formato padrão. Chamar de novo troca o handler em vez de duplicar as linhas.
    """
    logger = logging.getLogger(GRAPH_LOGGER_NAME)
    for handler in list(logger.handlers):
        if isinstance(handler.formatter, RunTrailFormatter):
            logger.removeHandler(handler)
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(RunTrailFormatter())
    logger.addHandler(handler)
    logger.propagate = False
    return handler
