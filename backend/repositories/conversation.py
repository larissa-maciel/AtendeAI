from sqlalchemy import select
from sqlalchemy.orm import Session

from models import Conversation


class ConversationRepository:
    """Acesso às conversas. Não faz commit: quem chama controla a transação."""

    @staticmethod
    def add(db: Session, conversation: Conversation) -> Conversation:
        """Inclui a conversa na sessão e gera o id dela."""
        db.add(conversation)
        db.flush()
        return conversation

    @staticmethod
    def get_for_user(db: Session, user_id: int, conversation_id: int) -> Conversation | None:
        """Busca a conversa pelo id, só se ela pertencer ao cliente informado.

        A conversa de outro cliente nunca é devolvida, então quem pede não
        consegue distinguir "não existe" de "é de outra pessoa".
        """
        statement = select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id,
        )
        return db.scalars(statement).first()
