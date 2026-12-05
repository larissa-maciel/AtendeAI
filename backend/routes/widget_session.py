from fastapi import APIRouter, status

from controllers.widget_session import WidgetSessionController
from routes.dependencies import DbSession
from routes.widget_dependencies import OriginHeader, SessionSignerDep, WidgetContextDep
from schemas import (
    RestrictionsUpdateRequest,
    WidgetProfileResponse,
    WidgetSessionCreateRequest,
    WidgetSessionResponse,
)

router = APIRouter(prefix="/widget", tags=["widget"])


@router.post("/sessions", response_model=WidgetSessionResponse, status_code=status.HTTP_201_CREATED)
def open_session(
    request: WidgetSessionCreateRequest,
    signer: SessionSignerDep,
    db: DbSession,
    origin: OriginHeader = None,
) -> WidgetSessionResponse:
    """Abre a sessão do widget: de um convidado, ou do cliente logado no site, com o token assinado pelo restaurante."""
    return WidgetSessionController.open(request, origin, signer, db)


@router.get("/me", response_model=WidgetProfileResponse)
def get_profile(context: WidgetContextDep) -> WidgetProfileResponse:
    """Devolve o restaurante e o cliente da sessão, com as restrições atuais."""
    return WidgetSessionController.profile(context.restaurant, context.user)


@router.put("/me/restrictions", response_model=WidgetProfileResponse)
def replace_restrictions(
    context: WidgetContextDep, request: RestrictionsUpdateRequest, db: DbSession
) -> WidgetProfileResponse:
    """Substitui as restrições do convidado; o cliente identificado recebe `403`."""
    return WidgetSessionController.replace_restrictions(context.restaurant, context.user, request, db)
