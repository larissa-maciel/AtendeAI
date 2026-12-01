from decimal import Decimal
from pathlib import Path

from sqlalchemy.orm import Session

from models import Dish, Restaurant
from repositories import DishRepository, RestaurantRepository
from services.ingestion.rag import DishIndexStore, reindex_all
from tests.fakes import KeywordEmbeddings


def restaurant_with_menu(db: Session, name: str, dish_names: list[str]) -> tuple[int, list[Dish]]:
    """Cria um restaurante com um cardápio já gravado no SQL."""
    restaurant = RestaurantRepository.add(db, Restaurant(name=name))
    dishes = [
        Dish(position=index, name=dish_name, ingredients=[], price=Decimal("10.00"))
        for index, dish_name in enumerate(dish_names)
    ]
    saved = DishRepository.replace_for_restaurant(db, restaurant.id, dishes)
    db.commit()
    return restaurant.id, saved


def test_reindex_rebuilds_every_restaurant_with_menu(db_session: Session, tmp_path: Path) -> None:
    """Todos os restaurantes com cardápio ganham índice novo, e o resultado vem do SQL."""
    first_id, first_dishes = restaurant_with_menu(db_session, "Cantina", ["Risoto cogumelos", "Pudim"])
    second_id, second_dishes = restaurant_with_menu(db_session, "Bistrô", ["Lasanha massa"])
    store = DishIndexStore(tmp_path, KeywordEmbeddings())

    rebuilt = reindex_all(db_session, store)

    assert rebuilt == [first_id, second_id]
    assert store.search(first_id, "risoto")[0].dish_id == first_dishes[0].id
    assert store.search(second_id, "lasanha")[0].dish_id == second_dishes[0].id


def test_reindex_skips_restaurants_without_menu(db_session: Session, tmp_path: Path) -> None:
    """Restaurante sem pratos não ganha índice."""
    restaurant_with_menu(db_session, "Cantina", ["Pudim"])
    empty = RestaurantRepository.add(db_session, Restaurant(name="Sem cardápio"))
    db_session.commit()
    store = DishIndexStore(tmp_path, KeywordEmbeddings())

    reindex_all(db_session, store)

    assert store.has_index(empty.id) is False


def test_reindex_recovers_after_model_change(db_session: Session, tmp_path: Path) -> None:
    """Depois de trocar o modelo, a reindexação a partir do SQL devolve índices consistentes."""
    from tests.fakes import OtherDimensionEmbeddings

    restaurant_id, dishes = restaurant_with_menu(db_session, "Cantina", ["Risoto cogumelos", "Pudim"])
    DishIndexStore(tmp_path, OtherDimensionEmbeddings()).rebuild(restaurant_id, dishes)
    current = DishIndexStore(tmp_path, KeywordEmbeddings())

    reindex_all(db_session, current)

    assert current.search(restaurant_id, "pudim")[0].dish_id == dishes[1].id
