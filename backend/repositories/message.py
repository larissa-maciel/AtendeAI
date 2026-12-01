from sqlalchemy.orm import Session
from typing import List

from models import Message

class MessageRepository:

    @staticmethod
    def save(db: Session, message: Message) -> Message:

        db.add(message)
        db.commit()
        db.refresh(message)

        return message
