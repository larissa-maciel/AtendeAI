from uuid import uuid4

from sqlalchemy.orm import Session

from models import User
from repositories import UserRepository

GUEST_NAME = "Visitante"
GUEST_EXTERNAL_ID_PREFIX = "guest-"


def create_guest(db: Session, restaurant_id: int) -> User:
    """Cria o cliente convidado de um visitante anônimo do widget, sem restrições.

    O `external_id` é gerado pelo servidor, com o prefixo `guest-` e um UUID:
    o visitante não escolhe a própria identidade, e o id não colide com os
    clientes do restaurante. As restrições do convidado são marcadas depois,
    pelos botões do widget.
    """
    guest = User(
        restaurant_id=restaurant_id,
        external_id=f"{GUEST_EXTERNAL_ID_PREFIX}{uuid4().hex}",
        name=GUEST_NAME,
        restrictions=[],
        is_guest=True,
    )
    return UserRepository.add(db, guest)
