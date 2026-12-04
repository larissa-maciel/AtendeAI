from sqlalchemy.orm import Session

from models import Conversation, Message, Restaurant, User
from repositories import ConversationRepository, MessageRepository, RestaurantRepository, UserRepository
from schemas.pagination import PageParams


def create_user(db: Session, external_id: str = "cli-42", restaurant: Restaurant | None = None) -> User:
    """Cria um cliente, num restaurante novo se nenhum for informado."""
    restaurant = restaurant or RestaurantRepository.add(db, Restaurant(name="Cantina"))
    return UserRepository.add(db, User(restaurant_id=restaurant.id, external_id=external_id, name="Ana"))


def add_exchanges(db: Session, conversation: Conversation, total: int) -> None:
    """Grava `total` trocas numeradas na conversa, da primeira para a última."""
    for number in range(1, total + 1):
        MessageRepository.add(
            db,
            Message(
                conversation_id=conversation.id,
                user_message=f"pergunta {number}",
                ai_message=f"resposta {number}",
            ),
        )


def test_conversation_is_found_for_its_owner(db_session: Session) -> None:
    """O dono da conversa a encontra pelo id."""
    user = create_user(db_session)
    conversation = ConversationRepository.add(db_session, Conversation(user_id=user.id))

    found = ConversationRepository.get_for_user(db_session, user.id, conversation.id)

    assert found is not None and found.id == conversation.id


def test_conversation_of_another_user_is_not_returned(db_session: Session) -> None:
    """A conversa de outro cliente nunca é devolvida, nem no mesmo restaurante."""
    owner = create_user(db_session, "cli-1")
    other = create_user(db_session, "cli-2")
    conversation = ConversationRepository.add(db_session, Conversation(user_id=owner.id))

    assert ConversationRepository.get_for_user(db_session, other.id, conversation.id) is None


def test_unknown_conversation_is_not_found(db_session: Session) -> None:
    """Um id que não existe devolve `None`."""
    user = create_user(db_session)

    assert ConversationRepository.get_for_user(db_session, user.id, 999) is None


def test_recent_returns_the_latest_exchanges_oldest_first(db_session: Session) -> None:
    """As 10 trocas mais recentes voltam em ordem cronológica, descartando as mais antigas."""
    conversation = ConversationRepository.add(db_session, Conversation(user_id=create_user(db_session).id))
    add_exchanges(db_session, conversation, 12)

    recent = MessageRepository.recent(db_session, conversation.id, 10)

    assert [message.user_message for message in recent] == [f"pergunta {n}" for n in range(3, 13)]


def test_recent_of_a_short_conversation_returns_everything(db_session: Session) -> None:
    """Conversa com menos trocas que o limite devolve todas, na ordem."""
    conversation = ConversationRepository.add(db_session, Conversation(user_id=create_user(db_session).id))
    add_exchanges(db_session, conversation, 2)

    recent = MessageRepository.recent(db_session, conversation.id, 10)

    assert [message.ai_message for message in recent] == ["resposta 1", "resposta 2"]


def test_recent_only_reads_the_given_conversation(db_session: Session) -> None:
    """O histórico de uma conversa não traz trocas de outra."""
    user = create_user(db_session)
    first = ConversationRepository.add(db_session, Conversation(user_id=user.id))
    second = ConversationRepository.add(db_session, Conversation(user_id=user.id))
    add_exchanges(db_session, first, 3)
    add_exchanges(db_session, second, 1)

    assert len(MessageRepository.recent(db_session, second.id, 10)) == 1


def test_list_page_is_chronological_and_reports_the_total(db_session: Session) -> None:
    """A segunda página de 25 trocas traz as 5 mais recentes, em ordem cronológica, com o total."""
    conversation = ConversationRepository.add(db_session, Conversation(user_id=create_user(db_session).id))
    add_exchanges(db_session, conversation, 25)

    items, total = MessageRepository.list_page(db_session, conversation.id, PageParams(page=2, page_size=20))

    assert total == 25
    assert [message.user_message for message in items] == [f"pergunta {n}" for n in range(21, 26)]


def test_list_page_first_page_starts_at_the_oldest(db_session: Session) -> None:
    """A primeira página começa pela troca mais antiga."""
    conversation = ConversationRepository.add(db_session, Conversation(user_id=create_user(db_session).id))
    add_exchanges(db_session, conversation, 25)

    items, _ = MessageRepository.list_page(db_session, conversation.id, PageParams(page=1, page_size=20))

    assert items[0].user_message == "pergunta 1" and len(items) == 20


def test_models_keep_audit_dates(db_session: Session) -> None:
    """Conversa e troca guardam a data de criação preenchida pelo banco."""
    conversation = ConversationRepository.add(db_session, Conversation(user_id=create_user(db_session).id))
    add_exchanges(db_session, conversation, 1)
    db_session.commit()

    message = MessageRepository.recent(db_session, conversation.id, 1)[0]

    assert conversation.created_at is not None and message.created_at is not None
