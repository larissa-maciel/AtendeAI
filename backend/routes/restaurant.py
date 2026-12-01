from fastapi import APIRouter, status

from controllers.restaurant import RestaurantController
from routes.dependencies import DbSession
from schemas import RestaurantCreateRequest, RestaurantResponse

router = APIRouter(prefix="/restaurants", tags=["restaurants"])


@router.post("", response_model=RestaurantResponse, status_code=status.HTTP_201_CREATED)
def create_restaurant(request: RestaurantCreateRequest, db: DbSession) -> RestaurantResponse:
    """Cadastra um restaurante."""
    return RestaurantController.create(request, db)
