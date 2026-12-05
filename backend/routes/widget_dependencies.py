from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from core.exceptions import UnauthorizedError
from core.settings import settings
from models import Restaurant, User
from routes.dependencies import DbSession
from services.widget import INVALID_SESSION_MESSAGE, WidgetSessionSigner, ensure_origin_allowed

session_bearer = HTTPBearer(
    scheme_name="WidgetSession",
    description="Sessão do widget, devolvida por `POST /widget/sessions`.",
    auto_error=False,
)

OriginHeader = Annotated[str | None, Header(description="Origem da página, enviada pelo navegador.")]


@dataclass(frozen=True)
class WidgetContext:
    """O restaurante e o cliente de uma requisição do widget, resolvidos pela sessão assinada."""

    restaurant: Restaurant
    user: User


def get_session_signer() -> WidgetSessionSigner:
    """Monta o assinador das sessões do widget com o segredo configurado."""
    return WidgetSessionSigner(settings.widget_session_secret.get_secret_value())


SessionSignerDep = Annotated[WidgetSessionSigner, Depends(get_session_signer)]


def get_widget_context(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Security(session_bearer)],
    signer: SessionSignerDep,
    db: DbSession,
    origin: OriginHeader = None,
) -> WidgetContext:
    """Resolve o restaurante e o cliente pela sessão do header `Authorization: Bearer`, e confere a origem.

    Nada do corpo, da rota ou da consulta escolhe o restaurante ou o cliente.
    Além da assinatura, confere que o cliente ainda existe e pertence ao
    restaurante da sessão: se um id um dia for reaproveitado, a sessão não
    cruza restaurantes. A origem é conferida em toda requisição, e não só na
    abertura da sessão, para uma sessão vazada não servir a outra página.
    """
    if credentials is None:
        raise UnauthorizedError(INVALID_SESSION_MESSAGE)
    claims = signer.verify(credentials.credentials)
    user = db.get(User, claims.user_id)
    if user is None or user.restaurant_id != claims.restaurant_id:
        raise UnauthorizedError(INVALID_SESSION_MESSAGE)
    ensure_origin_allowed(origin, user.restaurant)
    return WidgetContext(restaurant=user.restaurant, user=user)


WidgetContextDep = Annotated[WidgetContext, Depends(get_widget_context)]
