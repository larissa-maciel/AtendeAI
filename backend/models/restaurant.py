from typing import TYPE_CHECKING

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from data.database import Base
from models.mixins import TimestampMixin

if TYPE_CHECKING:
    from models.dish import Dish
    from models.user import User


class Restaurant(TimestampMixin, Base):
    """Restaurante cliente do AtendeAI, dono dos próprios clientes e do cardápio."""

    __tablename__ = "restaurants"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120))

    users: Mapped[list["User"]] = relationship(
        back_populates="restaurant",
        cascade="all, delete-orphan",
    )
    dishes: Mapped[list["Dish"]] = relationship(
        back_populates="restaurant",
        cascade="all, delete-orphan",
        order_by="Dish.position",
    )
