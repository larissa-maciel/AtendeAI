from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import JSON, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from data.database import Base
from models.mixins import TimestampMixin

if TYPE_CHECKING:
    from models.restaurant import Restaurant


class Dish(TimestampMixin, Base):
    """Prato do cardápio atual de um restaurante, extraído das fotos enviadas.

    `position` guarda a ordem em que o prato apareceu nas páginas, para que a
    listagem siga a ordem do cardápio impresso. Campos que a foto não traz
    ficam vazios: nada aqui é inventado.
    """

    __tablename__ = "dishes"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    restaurant_id: Mapped[int] = mapped_column(
        ForeignKey("restaurants.id", ondelete="CASCADE"),
        index=True,
    )
    position: Mapped[int]
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(String(1000))
    ingredients: Mapped[list[str]] = mapped_column(JSON, default=list)
    price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    category: Mapped[str | None] = mapped_column(String(100))

    restaurant: Mapped["Restaurant"] = relationship(back_populates="dishes")
