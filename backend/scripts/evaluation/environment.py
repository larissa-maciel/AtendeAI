from sqlalchemy.orm import Session

from models import Restaurant
from repositories import DishRepository, RestaurantRepository
from scripts.evaluation.menus import MENU_VARIANTS, MenuVariant, build_menu
from services.ingestion.rag import DishIndexStore


def publish_menus(db: Session, store: DishIndexStore) -> dict[MenuVariant, int]:
    """Cadastra um restaurante para cada cardápio de teste, grava os pratos e constrói os índices.

    Cada variante vira um restaurante próprio, então um mesmo grafo atende as
    duas: o que muda entre elas é só o `restaurant_id` do estado.
    """
    restaurant_ids: dict[MenuVariant, int] = {}
    for variant in MENU_VARIANTS:
        restaurant = RestaurantRepository.add(db, Restaurant(name=f"Estudo do validador ({variant})"))
        dishes = build_menu(variant)
        DishRepository.replace_for_restaurant(db, restaurant.id, dishes)
        db.commit()
        store.rebuild(restaurant.id, dishes)
        restaurant_ids[variant] = restaurant.id
    return restaurant_ids
