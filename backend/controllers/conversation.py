from repositories import ConversationRepository
from fastapi import Depends
from schemas import ConversationRequest, ConversationResponse, MessageResponse
from sqlalchemy.orm import Session
from data.database import get_db
from models import Conversation


class ConversationController:
    @staticmethod
    def create_conversation(request: ConversationRequest, db: Session = Depends(get_db)):
        conversation = ConversationRepository.save(db, Conversation(**request.model_dump()))
        return ConversationResponse.model_validate(conversation)

    @staticmethod
    def get_messages(conversation_id: int, db: Session = Depends(get_db)) -> list[MessageResponse]:
        messages = ConversationRepository.get_messages(db, conversation_id)
        return [MessageResponse.model_validate(message) for message in messages]
2
