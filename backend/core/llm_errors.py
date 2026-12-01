from collections.abc import Iterator
from contextlib import contextmanager

from groq import APIError

from core.exceptions import LLMUnavailableError

LLM_UNAVAILABLE_MESSAGE = "O serviço de inteligência artificial está indisponível no momento. Tente novamente."


@contextmanager
def llm_failures_as_unavailable() -> Iterator[None]:
    """Transforma qualquer falha da Groq (erro, limite de uso ou timeout) em `LLMUnavailableError`.

    Quem chama só precisa tratar um tipo de erro, e a causa original fica
    encadeada para aparecer no log sem chegar ao cliente da API.
    """
    try:
        yield
    except APIError as error:
        raise LLMUnavailableError(LLM_UNAVAILABLE_MESSAGE) from error
