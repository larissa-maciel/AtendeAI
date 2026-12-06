from typing import TYPE_CHECKING

from sqlalchemy import JSON, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.credentials import new_widget_key, new_widget_secret
from data.database import Base
from models.mixins import TimestampMixin

if TYPE_CHECKING:
    from models.dish import Dish
    from models.user import User


class Restaurant(TimestampMixin, Base):
    """Restaurante cliente do AtendeAI, dono dos próprios clientes e do cardápio.

    Todo restaurante nasce com as credenciais do widget, geradas como valor
    padrão das colunas: a `widget_key` é pública e identifica o restaurante na
    página dele; o `widget_secret` fica só com o backend do restaurante, que o
    usa para assinar o token do cliente logado. O segredo é guardado como
    recebido, porque a verificação da assinatura precisa do valor original.
    `widget_allowed_origins` lista as origens exatas em que o widget pode
    rodar; vazia, nenhuma origem é aceita.
    """

    __tablename__ = "restaurants"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120))
    widget_key: Mapped[str] = mapped_column(String(64), unique=True, index=True, default=new_widget_key)
    widget_secret: Mapped[str] = mapped_column(String(64), default=new_widget_secret)
    widget_allowed_origins: Mapped[list[str]] = mapped_column(JSON, default=list)

    users: Mapped[list["User"]] = relationship(
        back_populates="restaurant",
        cascade="all, delete-orphan",
    )
    dishes: Mapped[list["Dish"]] = relationship(
        back_populates="restaurant",
        cascade="all, delete-orphan",
        order_by="Dish.position",
    )
