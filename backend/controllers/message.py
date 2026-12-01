from fastapi import Depends
from sqlalchemy.orm import Session

from data.database import get_db
from models import Message
from repositories import MessageRepository
from schemas import MessageRequest, MessageResponse


class MessageController:
    @staticmethod
    def create_message(request: MessageRequest, db: Session = Depends(get_db)) -> MessageResponse:
        message = Message(
            **request.model_dump(),
            ai_message="Esta é uma resposta simulada do assistente.",
        )
        saved_message = MessageRepository.save(db, message)
        return MessageResponse.model_validate(saved_message)
