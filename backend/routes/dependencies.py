from typing import Annotated

from fastapi import Depends, Query
from sqlalchemy.orm import Session

from core.exceptions import NotFoundError
from data.database import get_db
from models import Restaurant, User
from repositories import RestaurantRepository, UserRepository
from schemas.pagination import PageParams

DbSession = Annotated[Session, Depends(get_db)]
PageQuery = Annotated[PageParams, Query()]


def get_restaurant(restaurant_id: int, db: DbSession) -> Restaurant:
    """Resolve o restaurante da rota ou responde `404`."""
    restaurant = RestaurantRepository.get(db, restaurant_id)
    if restaurant is None:
        raise NotFoundError("Restaurante não encontrado.")
    return restaurant


RestaurantDep = Annotated[Restaurant, Depends(get_restaurant)]


def get_user(external_id: str, restaurant: RestaurantDep, db: DbSession) -> User:
    """Resolve o cliente da rota dentro do restaurante da rota, ou responde `404`.

    A mensagem é a mesma quando o cliente existe só em outro restaurante, para
    não revelar dados de um restaurante a partir da rota de outro.
    """
    user = UserRepository.get_by_external_id(db, restaurant.id, external_id)
    if user is None:
        raise NotFoundError("Usuário não encontrado.")
    return user


UserDep = Annotated[User, Depends(get_user)]
