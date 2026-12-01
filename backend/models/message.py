from sqlalchemy import Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship

from data.database import Base


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    thread_id = Column(String, nullable=False, index=True)
    user_message = Column(String, nullable=False)
    ai_message = Column(String, nullable=True)
    create_at = Column(DateTime, server_default=func.now())

    conversation_id = Column(Integer, ForeignKey("conversations.id"), nullable=False)

    conversation = relationship(
        "Conversation",
        back_populates="messages"
    )
