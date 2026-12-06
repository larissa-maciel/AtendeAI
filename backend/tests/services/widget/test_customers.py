import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from core.exceptions import UnauthorizedError
from models import Restaurant, User
from repositories import RestaurantRepository, UserRepository
from schemas import CustomerClaims
from services.widget import GUEST_NAME, create_guest, upsert_customer


@pytest.fixture
def restaurant_id(db_session: Session) -> int:
    """Restaurante já cadastrado."""
    restaurant = RestaurantRepository.add(db_session, Restaurant(name="Cantina"))
    db_session.commit()
    return restaurant.id


def claims(sub: str = "cli-ana", name: str = "Ana", restrictions: list[str] | None = None) -> CustomerClaims:
    """Dados do cliente como viriam no token do restaurante."""
    return CustomerClaims(sub=sub, name=name, restrictions=restrictions or ["sem lactose"], exp=9999999999)


def count_users(db: Session) -> int:
    """Quantidade de clientes gravados."""
    return db.scalar(select(func.count()).select_from(User))


def test_first_entry_creates_the_identified_customer(db_session: Session, restaurant_id: int) -> None:
    user = upsert_customer(db_session, restaurant_id, claims())
    db_session.commit()

    assert (user.external_id, user.name, user.restrictions, user.is_guest) == ("cli-ana", "Ana", ["sem lactose"], False)


def test_next_entry_updates_name_and_restrictions(db_session: Session, restaurant_id: int) -> None:
    upsert_customer(db_session, restaurant_id, claims())
    db_session.commit()

    user = upsert_customer(db_session, restaurant_id, claims(name="Ana Souza", restrictions=["vegetariano"]))
    db_session.commit()

    assert (user.name, user.restrictions) == ("Ana Souza", ["vegetariano"])
    assert count_users(db_session) == 1


def test_token_never_resolves_a_guest(db_session: Session, restaurant_id: int) -> None:
    guest = create_guest(db_session, restaurant_id)
    db_session.commit()

    with pytest.raises(UnauthorizedError):
        upsert_customer(db_session, restaurant_id, claims(sub=guest.external_id, name="Intrusa"))

    db_session.refresh(guest)
    assert (guest.name, guest.restrictions, guest.is_guest) == (GUEST_NAME, [], True)


def test_simultaneous_first_entries_end_with_one_updated_customer(
    db_session: Session, restaurant_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    upsert_customer(db_session, restaurant_id, claims())
    db_session.commit()
    original_get = UserRepository.get_by_external_id
    lookups: list[int] = []

    def lookup_missing_the_first_time(db: Session, restaurant: int, external_id: str) -> User | None:
        """Na primeira busca, finge que outra requisição ainda não tinha gravado o cliente."""
        lookups.append(1)
        return None if len(lookups) == 1 else original_get(db, restaurant, external_id)

    monkeypatch.setattr(UserRepository, "get_by_external_id", staticmethod(lookup_missing_the_first_time))

    user = upsert_customer(db_session, restaurant_id, claims(restrictions=["vegano"]))
    db_session.commit()

    assert user.restrictions == ["vegano"]
    assert count_users(db_session) == 1


def test_guest_is_created_by_the_server_without_restrictions(db_session: Session, restaurant_id: int) -> None:
    first = create_guest(db_session, restaurant_id)
    second = create_guest(db_session, restaurant_id)
    db_session.commit()

    assert first.external_id.startswith("guest-")
    assert first.external_id != second.external_id
    assert (first.name, first.restrictions, first.is_guest) == (GUEST_NAME, [], True)
