from fastapi import APIRouter, Depends, status

from controllers.restaurant import RestaurantController
from core.admin_auth import require_admin_key
from routes.dependencies import DbSession
from schemas import RestaurantCreateRequest, RestaurantResponse

router = APIRouter(prefix="/restaurants", tags=["restaurants"], dependencies=[Depends(require_admin_key)])


@router.post("", response_model=RestaurantResponse, status_code=status.HTTP_201_CREATED)
def create_restaurant(request: RestaurantCreateRequest, db: DbSession) -> RestaurantResponse:
    """Cadastra um restaurante."""
    return RestaurantController.create(request, db)
