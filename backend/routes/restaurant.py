from fastapi import APIRouter, Depends, status

from controllers.restaurant import RestaurantController
from core.admin_auth import require_admin_key
from routes.dependencies import DbSession, RestaurantDep
from schemas import (
    RestaurantCreatedResponse,
    RestaurantCreateRequest,
    RestaurantResponse,
    WidgetOriginsUpdateRequest,
)

router = APIRouter(prefix="/restaurants", tags=["restaurants"], dependencies=[Depends(require_admin_key)])


@router.post("", response_model=RestaurantCreatedResponse, status_code=status.HTTP_201_CREATED)
def create_restaurant(request: RestaurantCreateRequest, db: DbSession) -> RestaurantCreatedResponse:
    """Cadastra um restaurante e devolve as credenciais do widget; o segredo só aparece nesta resposta."""
    return RestaurantController.create(request, db)


@router.put("/{restaurant_id}/widget-origins", response_model=RestaurantResponse)
def replace_widget_origins(
    restaurant: RestaurantDep, request: WidgetOriginsUpdateRequest, db: DbSession
) -> RestaurantResponse:
    """Substitui as origens em que o widget do restaurante pode rodar, sem devolver o segredo."""
    return RestaurantController.replace_widget_origins(restaurant, request, db)
