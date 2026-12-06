from sqlalchemy.orm import Session

from models import Restaurant, User
from repositories import RestaurantRepository


def add_restaurant(db: Session, name: str) -> Restaurant:
    """Cadastra um restaurante e confirma a transação."""
    restaurant = RestaurantRepository.add(db, Restaurant(name=name))
    db.commit()
    return restaurant


def test_every_restaurant_is_born_with_its_own_widget_credentials(db_session: Session) -> None:
    first = add_restaurant(db_session, "Cantina")
    second = add_restaurant(db_session, "Bistrô")

    assert first.widget_key.startswith("rk_pub_")
    assert first.widget_secret.startswith("rk_sec_")
    assert first.widget_allowed_origins == []
    assert first.widget_key != second.widget_key
    assert first.widget_secret != second.widget_secret


def test_restaurant_is_found_by_its_widget_key(db_session: Session) -> None:
    restaurant = add_restaurant(db_session, "Cantina")
    add_restaurant(db_session, "Bistrô")

    assert RestaurantRepository.get_by_widget_key(db_session, restaurant.widget_key) is restaurant


def test_unknown_widget_key_finds_nothing(db_session: Session) -> None:
    add_restaurant(db_session, "Cantina")

    assert RestaurantRepository.get_by_widget_key(db_session, "rk_pub_nao-existe") is None


def test_users_are_not_guests_by_default(db_session: Session) -> None:
    restaurant = add_restaurant(db_session, "Cantina")
    user = User(restaurant_id=restaurant.id, external_id="cli-42", name="Ana")
    db_session.add(user)
    db_session.commit()

    assert user.is_guest is False
