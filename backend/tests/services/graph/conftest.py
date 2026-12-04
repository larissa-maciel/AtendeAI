from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from models import Dish, Restaurant
from repositories import DishRepository, RestaurantRepository
from services.ingestion.rag import DishIndexStore
from tests.fakes import KeywordEmbeddings

FIRST_MENU = [
    ("Risoto de cogumelos", ["arroz", "cogumelos", "manteiga"]),
    ("Lasanha", ["massa", "carne", "queijo"]),
    ("Pudim", ["leite condensado", "doce"]),
]
SECOND_MENU = [("Salmão grelhado", ["salmão", "limão"]), ("Lasanha de outro", ["massa", "queijo"])]


class MenuEnvironment:
    """Dois restaurantes com cardápio indexado e um terceiro sem cardápio, para os testes do grafo."""

    def __init__(self, db: Session, store: DishIndexStore) -> None:
        """Cria os restaurantes, grava os pratos e constrói os índices."""
        self.db = db
        self.store = store
        self.first = self.publish("Cantina", FIRST_MENU)
        self.second = self.publish("Bistrô", SECOND_MENU)
        self.empty = RestaurantRepository.add(db, Restaurant(name="Sem cardápio")).id

    def publish(self, name: str, menu: list[tuple[str, list[str]]]) -> int:
        """Cadastra um restaurante com o cardápio informado e devolve o id dele."""
        restaurant = RestaurantRepository.add(self.db, Restaurant(name=name))
        dishes = [
            Dish(position=index, name=dish_name, ingredients=ingredients, price=Decimal("30.00"))
            for index, (dish_name, ingredients) in enumerate(menu)
        ]
        DishRepository.replace_for_restaurant(self.db, restaurant.id, dishes)
        self.db.commit()
        self.store.rebuild(restaurant.id, dishes)
        return restaurant.id


@pytest.fixture
def menu_env(db_session: Session, tmp_path: Path) -> MenuEnvironment:
    """Ambiente com cardápios indexados com embeddings falsos por palavra-chave."""
    return MenuEnvironment(db_session, DishIndexStore(tmp_path / "indexes", KeywordEmbeddings()))
