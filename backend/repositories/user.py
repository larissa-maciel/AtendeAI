from sqlalchemy import select
from sqlalchemy.orm import Session

from models import User


class UserRepository:
    """Acesso aos clientes dos restaurantes. Não faz commit: quem chama controla a transação."""

    @staticmethod
    def add(db: Session, user: User) -> User:
        """Inclui o cliente na sessão e gera o id dele."""
        db.add(user)
        db.flush()
        return user

    @staticmethod
    def get_by_external_id(db: Session, restaurant_id: int, external_id: str) -> User | None:
        """Busca um cliente pelo id que ele tem no sistema do restaurante.

        A busca sempre filtra pelo restaurante: um cliente de outro restaurante
        com o mesmo `external_id` nunca é devolvido.
        """
        statement = select(User).where(
            User.restaurant_id == restaurant_id,
            User.external_id == external_id,
        )
        return db.scalars(statement).first()
