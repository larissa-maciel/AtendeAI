from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from data.database import Base
from models.mixins import TimestampMixin

if TYPE_CHECKING:
    from models.message import Message
    from models.user import User


class Conversation(TimestampMixin, Base):
    """Conversa de um cliente com o assistente do restaurante.

    A conversa é o fio do histórico: ela pertence a um único cliente, e só ele
    consegue continuá-la ou lê-la. Cada troca de mensagens fica em `Message`.
    """

    __tablename__ = "conversations"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
    )

    user: Mapped["User"] = relationship(back_populates="conversations")
    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="Message.id",
    )
