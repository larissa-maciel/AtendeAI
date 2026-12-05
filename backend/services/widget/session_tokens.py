import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt

from core.exceptions import UnauthorizedError

INVALID_SESSION_MESSAGE = "Sessão inválida ou expirada."
SESSION_ALGORITHM = "HS256"
SESSION_TYPE = "widget_session"
SESSION_LIFETIME = timedelta(days=7)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class IssuedSession:
    """Sessão emitida: o token que o widget guarda e até quando ele vale."""

    token: str
    expires_at: datetime


@dataclass(frozen=True)
class SessionClaims:
    """O que a sessão assinada garante: de qual restaurante e de qual cliente ela é."""

    restaurant_id: int
    user_id: int


class WidgetSessionSigner:
    """Emite e confere as sessões do widget, assinadas pelo AtendeAI.

    A sessão é um JWT HS256 com o restaurante e o cliente, assinado com o
    segredo das sessões. Ela não fica guardada no banco: quem tem o segredo
    confere a assinatura e a validade. Assim, as rotas do widget leem o
    restaurante e o cliente da sessão, e nunca de algo que o navegador escolhe.
    Trocar o segredo derruba todas as sessões de uma vez.

    Recebe o segredo por injeção, o que permite usar um segredo de teste.
    """

    def __init__(self, secret: str, lifetime: timedelta = SESSION_LIFETIME) -> None:
        """Guarda o segredo e a validade máxima de cada sessão."""
        self.secret = secret
        self.lifetime = lifetime

    def issue(
        self,
        restaurant_id: int,
        user_id: int,
        not_after: datetime | None = None,
        now: datetime | None = None,
    ) -> IssuedSession:
        """Emite a sessão de um cliente, válida pela validade máxima ou até `not_after`, o que vier antes.

        `not_after` é a validade do token do restaurante, quando a sessão nasce
        de um cliente logado: se o site parar de renovar o token (o cliente saiu),
        a sessão morre junto, em vez de durar a semana inteira.
        """
        issued_at = (now or datetime.now(UTC)).replace(microsecond=0)
        expires_at = issued_at + self.lifetime
        if not_after is not None and not_after < expires_at:
            expires_at = not_after
        claims = {
            "typ": SESSION_TYPE,
            "rid": restaurant_id,
            "uid": user_id,
            "iat": int(issued_at.timestamp()),
            "exp": int(expires_at.timestamp()),
        }
        token = jwt.encode(claims, self.secret, algorithm=SESSION_ALGORITHM)
        return IssuedSession(token, datetime.fromtimestamp(claims["exp"], UTC))

    def verify(self, token: str) -> SessionClaims:
        """Confere a assinatura, a validade e o tipo da sessão, e devolve o restaurante e o cliente dela.

        Qualquer recusa levanta `UnauthorizedError` com a mesma mensagem; o
        motivo vai para o log, sem o token.
        """
        try:
            payload = jwt.decode(
                token,
                self.secret,
                algorithms=[SESSION_ALGORITHM],
                options={"require": ["exp", "rid", "uid"]},
            )
        except jwt.InvalidTokenError as error:
            logger.info("Widget session rejected: %s.", type(error).__name__)
            raise UnauthorizedError(INVALID_SESSION_MESSAGE) from None
        restaurant_id, user_id = payload.get("rid"), payload.get("uid")
        if payload.get("typ") != SESSION_TYPE or not isinstance(restaurant_id, int) or not isinstance(user_id, int):
            logger.info("Widget session rejected: unexpected claims.")
            raise UnauthorizedError(INVALID_SESSION_MESSAGE)
        return SessionClaims(restaurant_id, user_id)
