from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from controllers.message import CONVERSATION_NOT_FOUND_MESSAGE
from core.exceptions import NotFoundError, UnauthorizedError
from core.settings import settings
from models import Conversation, Restaurant, User
from repositories import ConversationRepository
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


def get_widget_conversation(conversation_id: int, context: WidgetContextDep, db: DbSession) -> Conversation:
    """Resolve a conversa da rota, que precisa ser do cliente da sessão, ou responde `404`.

    A conversa de outro cliente, inclusive a do convidado no mesmo navegador
    depois de entrar como cliente identificado, tem a mesma resposta de uma
    conversa que não existe.
    """
    conversation = ConversationRepository.get_for_user(db, context.user.id, conversation_id)
    if conversation is None:
        raise NotFoundError(CONVERSATION_NOT_FOUND_MESSAGE)
    return conversation


WidgetConversationDep = Annotated[Conversation, Depends(get_widget_conversation)]
