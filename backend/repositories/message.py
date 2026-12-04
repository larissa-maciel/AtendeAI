from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models import Message
from schemas.pagination import PageParams


class MessageRepository:
    """Acesso às trocas de mensagens. Não faz commit: quem chama controla a transação.

    A ordem cronológica é dada pelo `id`, que só cresce: a data de criação tem
    resolução de segundos no SQLite e empataria trocas seguidas.
    """

    @staticmethod
    def add(db: Session, message: Message) -> Message:
        """Inclui a troca na sessão e gera o id dela."""
        db.add(message)
        db.flush()
        return message

    @staticmethod
    def recent(db: Session, conversation_id: int, limit: int) -> list[Message]:
        """Devolve as `limit` trocas mais recentes da conversa, da mais antiga para a mais nova."""
        statement = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.id.desc())
            .limit(limit)
        )
        return list(reversed(list(db.scalars(statement))))

    @staticmethod
    def list_page(
        db: Session, conversation_id: int, params: PageParams
    ) -> tuple[list[Message], int]:
        """Devolve uma página das trocas da conversa, em ordem cronológica, e o total."""
        total = db.scalar(
            select(func.count()).select_from(Message).where(Message.conversation_id == conversation_id)
        )
        statement = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.id)
            .offset(params.offset)
            .limit(params.page_size)
        )
        return list(db.scalars(statement)), total or 0
