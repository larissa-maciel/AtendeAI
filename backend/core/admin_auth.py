import hmac
from typing import Annotated

from fastapi import Security
from fastapi.security import APIKeyHeader

from core.exceptions import UnauthorizedError
from core.settings import settings

ADMIN_KEY_HEADER = "X-API-Key"
INVALID_ADMIN_KEY_MESSAGE = "Chave de administração ausente ou inválida."

admin_key_header = APIKeyHeader(
    name=ADMIN_KEY_HEADER,
    scheme_name="AdminApiKey",
    description="Chave de administração (`ADMIN_API_KEY`), exigida nas rotas de `/restaurants`.",
    auto_error=False,
)


def require_admin_key(api_key: Annotated[str | None, Security(admin_key_header)]) -> None:
    """Exige no header `X-API-Key` a chave de administração configurada, ou responde `401`.

    A comparação é feita em tempo constante (`hmac.compare_digest`), para o
    tempo da resposta não revelar quantos caracteres da chave estavam certos.
    A mensagem é a mesma para chave ausente e errada, e nunca repete o valor
    recebido. O `APIKeyHeader` faz a documentação interativa marcar as rotas
    protegidas e oferecer o campo para informar a chave.
    """
    expected = settings.admin_api_key.get_secret_value().encode("utf-8")
    received = (api_key or "").encode("utf-8")
    if not api_key or not hmac.compare_digest(received, expected):
        raise UnauthorizedError(INVALID_ADMIN_KEY_MESSAGE)
