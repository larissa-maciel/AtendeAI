import logging
from collections.abc import Sequence

from core.exceptions import ForbiddenError
from models import Restaurant
from schemas.fields import normalize_origin

ORIGIN_NOT_ALLOWED_MESSAGE = "Origem não autorizada para este widget."

logger = logging.getLogger(__name__)


def ensure_origin_allowed(origin: str | None, restaurant: Restaurant) -> None:
    """Recusa com `403` a requisição do widget que não vem de uma origem permitida do restaurante.

    É conferida em toda rota do widget, antes de qualquer cliente ser criado
    ou LLM ser chamado. A origem recusada vai para o log, para o restaurante
    descobrir que esqueceu de cadastrar o próprio site.
    """
    if not is_origin_allowed(origin, restaurant.widget_allowed_origins):
        logger.info("Widget request refused for restaurant %s: origin %r not allowed.", restaurant.id, origin)
        raise ForbiddenError(ORIGIN_NOT_ALLOWED_MESSAGE)


def is_origin_allowed(origin: str | None, allowed_origins: Sequence[str]) -> bool:
    """Diz se a origem da requisição está entre as origens permitidas do widget do restaurante.

    A origem vem do header `Origin`, que o navegador manda sozinho em toda
    requisição do widget a outro endereço. Ela é normalizada do mesmo jeito que
    as origens do cadastro, e a comparação é exata (esquema, host e porta).
    Origem ausente, malformada ou lista vazia nega: a chave pública fica no
    HTML, e essa lista é o que impede outro site de usá-la no navegador dos
    visitantes dele.
    """
    if not origin or not allowed_origins:
        return False
    try:
        normalized = normalize_origin(origin)
    except ValueError:
        return False
    return normalized in allowed_origins
