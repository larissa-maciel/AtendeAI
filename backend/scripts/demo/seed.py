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
DEMO_WIDGET_KEY = "rk_pub_demo_cantina_da_nonna"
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
    """Cria ou atualiza a Cantina da Nonna, com a chave fixa, a origem da demonstração, o cardápio e o índice de busca.

    O restaurante é encontrado pelo nome, para rodar o seed de novo não
    duplicar nada: a chave e as origens são regravadas, o cardápio é
    substituído e o índice é reconstruído. O cardápio vem de um arquivo, sem
    OCR nem LLM, para a demonstração não depender da Groq para existir.

    A chave pública da Cantina é fixa, ao contrário da dos restaurantes
    cadastrados pela API, para a página de demonstração trazer a tag do
    widget escrita no HTML, como um restaurante real a colaria. A chave é
    pública de qualquer forma, e a Cantina só aceita a origem da demonstração.
    O segredo do widget continua sorteado e só no banco.
    """
    statement = select(Restaurant).where(Restaurant.name == DEMO_RESTAURANT_NAME).order_by(Restaurant.id)
    restaurant = db.scalars(statement).first()
    if restaurant is None:
        restaurant = RestaurantRepository.add(db, Restaurant(name=DEMO_RESTAURANT_NAME))
    restaurant.widget_key = DEMO_WIDGET_KEY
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
    customers: Sequence[DemoCustomer] = DEMO_CUSTOMERS,
    now: datetime | None = None,
) -> str:
    """Monta o `demo-config.js` da página de demonstração: os tokens dos clientes de teste para o "Entrar como…".

    A chave pública e o endereço da API ficam na tag do widget, escrita no
    HTML. O arquivo leva só os tokens, que dependem do segredo sorteado para
    a Cantina neste banco; o segredo em si fica no banco, como num
    restaurante real ficaria no backend dele.
    """
    moment = now or datetime.now(UTC)
    config = {
        "customers": [
            {"label": customer.label, "token": sign_customer_token(restaurant, customer, moment)}
            for customer in customers
        ],
    }
    return f"window.ATENDEAI_DEMO = {json.dumps(config, ensure_ascii=False, indent=2)};\n"
