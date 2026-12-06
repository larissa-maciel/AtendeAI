import json
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from models import Dish, Restaurant
from repositories import DishRepository, RestaurantRepository
from scripts.demo.customers import DEMO_CUSTOMERS, DemoCustomer
from services.ingestion.rag import DishIndexStore

DEMO_RESTAURANT_NAME = "Cantina da Nonna"
DEMO_ORIGINS = ("http://localhost:8030",)
CUSTOMER_TOKEN_LIFETIME = timedelta(days=30)
MENU_FILE = Path(__file__).with_name("cantina_menu.json")


def load_menu() -> list[Dish]:
    """Lê o cardápio fixo da Cantina da Nonna, na ordem em que os pratos aparecem."""
    items = json.loads(MENU_FILE.read_text(encoding="utf-8"))
    return [
        Dish(
            position=position,
            name=item["name"],
            description=item["description"],
            ingredients=list(item["ingredients"]),
            price=Decimal(item["price"]),
            category=item["category"],
        )
        for position, item in enumerate(items)
    ]


def seed_restaurant(db: Session, store: DishIndexStore) -> Restaurant:
    """Cria ou atualiza a Cantina da Nonna, com a origem da demonstração, o cardápio fixo e o índice de busca.

    O restaurante é encontrado pelo nome, para rodar o seed de novo não
    duplicar nada: as origens são regravadas, o cardápio é substituído e o
    índice é reconstruído. A chave e o segredo do widget nascem com o
    restaurante e não mudam entre execuções. O cardápio vem de um arquivo,
    sem OCR nem LLM, para a demonstração não depender da Groq para existir.
    """
    statement = select(Restaurant).where(Restaurant.name == DEMO_RESTAURANT_NAME).order_by(Restaurant.id)
    restaurant = db.scalars(statement).first()
    if restaurant is None:
        restaurant = RestaurantRepository.add(db, Restaurant(name=DEMO_RESTAURANT_NAME))
    restaurant.widget_allowed_origins = list(DEMO_ORIGINS)
    dishes = DishRepository.replace_for_restaurant(db, restaurant.id, load_menu())
    db.commit()
    store.rebuild(restaurant.id, dishes)
    return restaurant


def sign_customer_token(restaurant: Restaurant, customer: DemoCustomer, now: datetime) -> str:
    """Assina o token do cliente de teste, como o backend de um restaurante faria no login dele.

    Só o seed emite tokens de cliente: o AtendeAI apenas os confere. A
    validade de 30 dias evita refazer a demonstração a cada hora; num site
    real, o token dura pouco e é renovado a cada página.
    """
    claims = {
        "sub": customer.external_id,
        "name": customer.name,
        "restrictions": list(customer.restrictions),
        "exp": int((now + CUSTOMER_TOKEN_LIFETIME).timestamp()),
    }
    return jwt.encode(claims, restaurant.widget_secret, algorithm="HS256")


def render_demo_config(
    restaurant: Restaurant,
    api_url: str,
    customers: Sequence[DemoCustomer] = DEMO_CUSTOMERS,
    now: datetime | None = None,
) -> str:
    """Monta o `demo-config.js` da página de demonstração: a chave pública, o endereço da API e os tokens.

    Só leva o que a página precisa e pode ver: o segredo do widget fica no
    banco, como num restaurante real ficaria no backend dele.
    """
    moment = now or datetime.now(UTC)
    config = {
        "apiUrl": api_url,
        "restaurantKey": restaurant.widget_key,
        "restaurantName": restaurant.name,
        "customers": [
            {"label": customer.label, "token": sign_customer_token(restaurant, customer, moment)}
            for customer in customers
        ],
    }
    return f"window.ATENDEAI_DEMO = {json.dumps(config, ensure_ascii=False, indent=2)};\n"
