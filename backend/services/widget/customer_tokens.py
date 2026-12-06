import logging

import jwt
from pydantic import ValidationError

from core.exceptions import UnauthorizedError
from schemas import CustomerClaims

INVALID_CUSTOMER_TOKEN_MESSAGE = "Identificação do cliente inválida ou expirada."
CUSTOMER_TOKEN_ALGORITHM = "HS256"

logger = logging.getLogger(__name__)


def verify_customer_token(token: str, widget_secret: str) -> CustomerClaims:
    """Confere o token que o backend do restaurante assinou e devolve os dados do cliente logado.

    O token é um JWT HS256 assinado com o segredo do widget do restaurante:
    como cada restaurante tem o próprio segredo, um token de outro restaurante
    não passa na assinatura. O algoritmo aceito é fixo, o que impede tokens
    com `alg: none` ou com outro algoritmo escolhido por quem os forjou, e
    `exp` e `sub` são obrigatórios. Nome e restrições seguem as regras do
    cadastro.

    Qualquer recusa levanta `UnauthorizedError` com a mesma mensagem: quem
    tenta não descobre se errou a assinatura, a validade ou os dados. O motivo
    vai para o log, sem o token nem os valores recebidos.
    """
    try:
        payload = jwt.decode(
            token,
            widget_secret,
            algorithms=[CUSTOMER_TOKEN_ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
    except jwt.ExpiredSignatureError:
        logger.info("Customer token rejected: expired.")
        raise UnauthorizedError(INVALID_CUSTOMER_TOKEN_MESSAGE) from None
    except jwt.InvalidTokenError as error:
        logger.info("Customer token rejected: %s.", type(error).__name__)
        raise UnauthorizedError(INVALID_CUSTOMER_TOKEN_MESSAGE) from None
    try:
        return CustomerClaims.model_validate(payload)
    except ValidationError as error:
        fields = sorted({str(item["loc"][0]) for item in error.errors() if item["loc"]})
        logger.info("Customer token rejected: invalid claims %s.", fields)
        raise UnauthorizedError(INVALID_CUSTOMER_TOKEN_MESSAGE) from None
