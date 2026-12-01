from sqlalchemy.orm import Session

from models import Conversation, Message


class ConversationRepository:

    @staticmethod
    def save(db: Session, conversation: Conversation) -> Conversation:

        db.add(conversation)
        db.commit()
        db.refresh(conversation)

        return conversation

    @staticmethod
    def get_messages(db: Session, conversation_id: int) -> list[Message]:
        return (
            db.query(Message)
            .filter(Message.conversation_id == conversation_id)
            .all()
        )
