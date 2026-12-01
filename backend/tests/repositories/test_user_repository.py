import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models import Restaurant, User
from repositories import RestaurantRepository, UserRepository


def create_restaurant(db: Session, name: str) -> Restaurant:
    """Cria um restaurante direto pelo repositório."""
    return RestaurantRepository.add(db, Restaurant(name=name))


def test_external_id_is_unique_within_restaurant(db_session: Session) -> None:
    """Dois clientes com o mesmo external_id no mesmo restaurante violam a unicidade."""
    restaurant = create_restaurant(db_session, "Cantina")
    UserRepository.add(db_session, User(restaurant_id=restaurant.id, external_id="cli-42", name="Ana"))

    with pytest.raises(IntegrityError):
        UserRepository.add(
            db_session, User(restaurant_id=restaurant.id, external_id="cli-42", name="Bia")
        )


def test_same_external_id_is_allowed_in_another_restaurant(db_session: Session) -> None:
    """O mesmo external_id pode existir em restaurantes diferentes."""
    first = create_restaurant(db_session, "Cantina")
    second = create_restaurant(db_session, "Bistrô")
    UserRepository.add(db_session, User(restaurant_id=first.id, external_id="cli-42", name="Ana"))
    UserRepository.add(db_session, User(restaurant_id=second.id, external_id="cli-42", name="Bia"))
    db_session.commit()

    assert UserRepository.get_by_external_id(db_session, first.id, "cli-42").name == "Ana"
    assert UserRepository.get_by_external_id(db_session, second.id, "cli-42").name == "Bia"


def test_get_by_external_id_ignores_other_restaurants(db_session: Session) -> None:
    """A busca não devolve cliente de outro restaurante."""
    first = create_restaurant(db_session, "Cantina")
    second = create_restaurant(db_session, "Bistrô")
    UserRepository.add(db_session, User(restaurant_id=second.id, external_id="cli-7", name="Caio"))
    db_session.commit()

    assert UserRepository.get_by_external_id(db_session, first.id, "cli-7") is None


def test_user_requires_existing_restaurant(db_session: Session) -> None:
    """A chave estrangeira impede cliente apontando para restaurante inexistente."""
    with pytest.raises(IntegrityError):
        UserRepository.add(db_session, User(restaurant_id=999, external_id="cli-1", name="Ana"))


def test_restrictions_default_to_empty_list(db_session: Session) -> None:
    """Cliente sem restrições informadas fica com lista vazia."""
    restaurant = create_restaurant(db_session, "Cantina")
    user = UserRepository.add(db_session, User(restaurant_id=restaurant.id, external_id="cli-1", name="Ana"))
    db_session.commit()
    db_session.refresh(user)

    assert user.restrictions == []
