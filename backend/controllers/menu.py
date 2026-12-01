from sqlalchemy.orm import Session

from core.uploads import UploadedFile, read_menu_images
from models import Restaurant
from repositories import DishRepository
from schemas import DishResponse, Page, PageParams
from services.ingestion.menu_ingestion import MenuIngestionService


class MenuController:
    """Casos de uso do cardápio de um restaurante."""

    @staticmethod
    def upload(
        restaurant: Restaurant,
        uploads: list[UploadedFile],
        service: MenuIngestionService,
        db: Session,
    ) -> list[DishResponse]:
        """Valida as imagens, substitui o cardápio do restaurante e devolve os pratos extraídos.

        Devolve a lista completa, sem paginar, porque ela é o resultado do envio:
        o restaurante a usa para conferir o que foi lido das fotos.
        """
        images = read_menu_images(uploads)
        dishes = service.ingest(db, restaurant.id, images)
        return [DishResponse.model_validate(dish) for dish in dishes]

    @staticmethod
    def list_dishes(restaurant: Restaurant, params: PageParams, db: Session) -> Page[DishResponse]:
        """Lista uma página dos pratos do cardápio atual do restaurante."""
        dishes, total = DishRepository.list_page(db, restaurant.id, params)
        return Page[DishResponse].build(
            [DishResponse.model_validate(dish) for dish in dishes], total, params
        )
