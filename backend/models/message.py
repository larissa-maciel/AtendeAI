from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from data.database import Base
from models.mixins import TimestampMixin

if TYPE_CHECKING:
    from models.conversation import Conversation


class Message(TimestampMixin, Base):
    """Uma troca da conversa: a mensagem do cliente e a resposta que ele recebeu.

    Só a resposta entregue é gravada. Rascunhos reprovados e feedbacks da
    validação existem apenas durante o processamento e nunca chegam aqui.
    """

    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"),
        index=True,
    )
    user_message: Mapped[str] = mapped_column(Text)
    ai_message: Mapped[str] = mapped_column(Text)

    conversation: Mapped["Conversation"] = relationship(back_populates="messages")
