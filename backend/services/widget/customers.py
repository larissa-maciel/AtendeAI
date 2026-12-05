import logging

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.exceptions import UnauthorizedError
from models import User
from repositories import UserRepository
from schemas import CustomerClaims
from services.widget.customer_tokens import INVALID_CUSTOMER_TOKEN_MESSAGE

logger = logging.getLogger(__name__)


def upsert_customer(db: Session, restaurant_id: int, claims: CustomerClaims) -> User:
    """Cria o cliente identificado na primeira entrada e atualiza nome e restrições nas seguintes.

    O cadastro do cliente logado é do restaurante: os dados chegam assinados
    no token a cada entrada, e o que está no banco passa a refletir o token
    mais recente. O token nunca resolve um convidado, para um restaurante não
    conseguir assumir a conversa de um visitante anônimo.

    Duas entradas simultâneas do mesmo cliente novo podem tentar criá-lo ao
    mesmo tempo: a restrição única `(restaurant_id, external_id)` recusa a
    segunda inserção, e o cliente que a primeira criou é relido e atualizado.
    """
    user = UserRepository.get_by_external_id(db, restaurant_id, claims.sub)
    if user is None:
        try:
            user = UserRepository.add(
                db,
                User(
                    restaurant_id=restaurant_id,
                    external_id=claims.sub,
                    name=claims.name,
                    restrictions=list(claims.restrictions),
                ),
            )
        except IntegrityError:
            db.rollback()
            user = UserRepository.get_by_external_id(db, restaurant_id, claims.sub)
            if user is None:
                raise
    if user.is_guest:
        logger.info("Customer token rejected: subject belongs to a guest.")
        raise UnauthorizedError(INVALID_CUSTOMER_TOKEN_MESSAGE)
    user.name = claims.name
    user.restrictions = list(claims.restrictions)
    return user
