from fastapi import APIRouter, Depends, UploadFile, status

from controllers.menu import MenuController
from core.admin_auth import require_admin_key
from routes.dependencies import DbSession, IngestionServiceDep, PageQuery, RestaurantDep
from schemas import DishResponse, Page

router = APIRouter(
    prefix="/restaurants/{restaurant_id}/menu", tags=["menu"], dependencies=[Depends(require_admin_key)]
)


@router.post("", response_model=list[DishResponse], status_code=status.HTTP_201_CREATED)
def upload_menu(
    restaurant: RestaurantDep,
    images: list[UploadFile],
    service: IngestionServiceDep,
    db: DbSession,
) -> list[DishResponse]:
    """Envia de 1 a 10 fotos do cardápio e substitui o cardápio anterior do restaurante.

    A rota é síncrona de propósito: o OCR e a chamada ao LLM bloqueiam, e assim
    rodam fora do laço de eventos.
    """
    return MenuController.upload(restaurant, images, service, db)


@router.get("/dishes", response_model=Page[DishResponse])
def list_dishes(restaurant: RestaurantDep, params: PageQuery, db: DbSession) -> Page[DishResponse]:
    """Lista, paginados, os pratos do cardápio atual do restaurante."""
    return MenuController.list_dishes(restaurant, params, db)
