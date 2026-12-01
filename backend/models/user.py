from typing import TYPE_CHECKING

from sqlalchemy import JSON, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from data.database import Base
from models.mixins import TimestampMixin

if TYPE_CHECKING:
    from models.conversation import Conversation
    from models.restaurant import Restaurant


class User(TimestampMixin, Base):
    """Cliente final de um restaurante, com as restrições alimentares dele.

    O `external_id` é o identificador do cliente no sistema do restaurante e só
    é único dentro do mesmo restaurante: dois restaurantes podem ter um cliente
    `cli-42` cada, sem relação entre eles.
    """

    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("restaurant_id", "external_id", name="uq_users_restaurant_external_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    restaurant_id: Mapped[int] = mapped_column(
        ForeignKey("restaurants.id", ondelete="CASCADE"),
        index=True,
    )
    external_id: Mapped[str] = mapped_column(String(128))
    name: Mapped[str] = mapped_column(String(120))
    restrictions: Mapped[list[str]] = mapped_column(JSON, default=list)

    restaurant: Mapped["Restaurant"] = relationship(back_populates="users")
    conversations: Mapped[list["Conversation"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )
