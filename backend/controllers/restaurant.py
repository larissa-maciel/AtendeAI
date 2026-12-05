from sqlalchemy.orm import Session

from models import Restaurant
from repositories import RestaurantRepository
from schemas import (
    RestaurantCreatedResponse,
    RestaurantCreateRequest,
    RestaurantResponse,
    WidgetOriginsUpdateRequest,
)


class RestaurantController:
    """Casos de uso de restaurante."""

    @staticmethod
    def create(request: RestaurantCreateRequest, db: Session) -> RestaurantCreatedResponse:
        """Cadastra um restaurante e devolve o id, as credenciais do widget e as origens permitidas.

        A chave e o segredo do widget nascem com o restaurante. Esta é a única
        resposta que traz o segredo: depois, ele só existe no banco e no
        backend do restaurante.
        """
        restaurant = RestaurantRepository.add(
            db,
            Restaurant(name=request.name, widget_allowed_origins=request.widget_allowed_origins),
        )
        db.commit()
        db.refresh(restaurant)
        return RestaurantCreatedResponse.model_validate(restaurant)

    @staticmethod
    def replace_widget_origins(
        restaurant: Restaurant, request: WidgetOriginsUpdateRequest, db: Session
    ) -> RestaurantResponse:
        """Substitui a lista inteira de origens em que o widget do restaurante pode rodar."""
        restaurant.widget_allowed_origins = request.widget_allowed_origins
        db.commit()
        db.refresh(restaurant)
        return RestaurantResponse.model_validate(restaurant)
