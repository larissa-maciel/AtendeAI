from sqlalchemy import Column, Integer, String
from sqlalchemy.orm import relationship

from data.database import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String, nullable=False)
    preferences = Column(String, nullable=False)

    conversation = relationship(
        "Conversation",
        back_populates="user",
        cascade="all, delete-orphan"
    )
