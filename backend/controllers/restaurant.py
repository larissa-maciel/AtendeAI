from sqlalchemy.orm import Session

from models import Restaurant
from repositories import RestaurantRepository
from schemas import RestaurantCreateRequest, RestaurantResponse


class RestaurantController:
    """Casos de uso de restaurante."""

    @staticmethod
    def create(request: RestaurantCreateRequest, db: Session) -> RestaurantResponse:
        """Cadastra um restaurante e devolve o id gerado."""
        restaurant = RestaurantRepository.add(db, Restaurant(name=request.name))
        db.commit()
        db.refresh(restaurant)
        return RestaurantResponse.model_validate(restaurant)
