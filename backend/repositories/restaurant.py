from sqlalchemy.orm import Session

from models import Restaurant


class RestaurantRepository:
    """Acesso aos restaurantes no banco. Não faz commit: quem chama controla a transação."""

    @staticmethod
    def add(db: Session, restaurant: Restaurant) -> Restaurant:
        """Inclui o restaurante na sessão e gera o id dele."""
        db.add(restaurant)
        db.flush()
        return restaurant

    @staticmethod
    def get(db: Session, restaurant_id: int) -> Restaurant | None:
        """Busca um restaurante pelo id."""
        return db.get(Restaurant, restaurant_id)
