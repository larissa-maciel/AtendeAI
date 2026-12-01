from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from models import Dish
from schemas.pagination import PageParams


class DishRepository:
    """Acesso aos pratos do cardápio. Não faz commit: quem chama controla a transação."""

    @staticmethod
    def replace_for_restaurant(db: Session, restaurant_id: int, dishes: list[Dish]) -> list[Dish]:
        """Apaga o cardápio atual do restaurante e inclui os pratos novos, gerando os ids.

        A troca só vale depois do commit de quem chamou; um rollback devolve o
        cardápio anterior intacto.
        """
        db.execute(delete(Dish).where(Dish.restaurant_id == restaurant_id))
        for dish in dishes:
            dish.restaurant_id = restaurant_id
        db.add_all(dishes)
        db.flush()
        return dishes

    @staticmethod
    def list_page(db: Session, restaurant_id: int, params: PageParams) -> tuple[list[Dish], int]:
        """Devolve uma página dos pratos do restaurante, na ordem do cardápio, e o total."""
        total = db.scalar(
            select(func.count()).select_from(Dish).where(Dish.restaurant_id == restaurant_id)
        )
        statement = (
            select(Dish)
            .where(Dish.restaurant_id == restaurant_id)
            .order_by(Dish.position, Dish.id)
            .offset(params.offset)
            .limit(params.page_size)
        )
        return list(db.scalars(statement)), total or 0

    @staticmethod
    def list_all(db: Session, restaurant_id: int) -> list[Dish]:
        """Devolve todos os pratos do restaurante, na ordem do cardápio."""
        statement = (
            select(Dish).where(Dish.restaurant_id == restaurant_id).order_by(Dish.position, Dish.id)
        )
        return list(db.scalars(statement))

    @staticmethod
    def get_many(db: Session, restaurant_id: int, dish_ids: list[int]) -> list[Dish]:
        """Busca pratos pelos ids, na mesma ordem pedida, só dentro do restaurante.

        Ids de outro restaurante ou que não existem mais são ignorados.
        """
        if not dish_ids:
            return []
        statement = select(Dish).where(Dish.restaurant_id == restaurant_id, Dish.id.in_(dish_ids))
        found = {dish.id: dish for dish in db.scalars(statement)}
        return [found[dish_id] for dish_id in dish_ids if dish_id in found]

    @staticmethod
    def count(db: Session, restaurant_id: int) -> int:
        """Quantidade de pratos no cardápio atual do restaurante."""
        total = db.scalar(
            select(func.count()).select_from(Dish).where(Dish.restaurant_id == restaurant_id)
        )
        return total or 0

    @staticmethod
    def restaurant_ids_with_menu(db: Session) -> list[int]:
        """Ids dos restaurantes que têm ao menos um prato cadastrado."""
        statement = select(Dish.restaurant_id).distinct().order_by(Dish.restaurant_id)
        return list(db.scalars(statement))
