import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models import Dish, Restaurant
from scripts.demo import DEMO_CUSTOMERS, DEMO_RESTAURANT_NAME, load_menu, render_demo_config, seed_restaurant
from services.ingestion.rag import DishIndexStore
from services.widget import verify_customer_token
from tests.conftest import TEST_ADMIN_API_KEY
from tests.fakes import KeywordEmbeddings

CONFIG_PREFIX = "window.ATENDEAI_DEMO = "


@pytest.fixture
def store(tmp_path: Path) -> DishIndexStore:
    """Índices numa pasta temporária, com embeddings falsos."""
    return DishIndexStore(tmp_path / "indexes", KeywordEmbeddings())


def parse_config(script: str) -> dict:
    """Lê o objeto que o `demo-config.js` atribui a `window.ATENDEAI_DEMO`."""
    assert script.startswith(CONFIG_PREFIX)
    return json.loads(script.removeprefix(CONFIG_PREFIX).rstrip().removesuffix(";"))


def test_first_run_creates_the_restaurant_and_a_searchable_menu(db_session: Session, store: DishIndexStore) -> None:
    restaurant = seed_restaurant(db_session, store)

    assert restaurant.name == DEMO_RESTAURANT_NAME
    assert restaurant.widget_allowed_origins == ["http://localhost:8030"]
    assert db_session.scalar(select(func.count()).select_from(Dish)) == len(load_menu())
    assert store.has_index(restaurant.id)
    assert store.search(restaurant.id, "risoto", k=3)


def test_second_run_duplicates_nothing(db_session: Session, store: DishIndexStore) -> None:
    first = seed_restaurant(db_session, store)
    key, secret = first.widget_key, first.widget_secret

    second = seed_restaurant(db_session, store)

    assert second.id == first.id
    assert (second.widget_key, second.widget_secret) == (key, secret)
    assert db_session.scalar(select(func.count()).select_from(Restaurant)) == 1
    assert db_session.scalar(select(func.count()).select_from(Dish)) == len(load_menu())


def test_config_tokens_are_signed_by_the_restaurant_and_carry_each_customer(
    db_session: Session, store: DishIndexStore
) -> None:
    restaurant = seed_restaurant(db_session, store)

    config = parse_config(render_demo_config(restaurant, "http://localhost:8000"))

    assert (config["apiUrl"], config["restaurantKey"]) == ("http://localhost:8000", restaurant.widget_key)
    assert [customer["label"] for customer in config["customers"]] == [
        "Ana (sem lactose)",
        "Bruno (alergia a amendoim)",
        "Carla (vegetariano)",
    ]
    for customer, entry in zip(DEMO_CUSTOMERS, config["customers"], strict=True):
        claims = verify_customer_token(entry["token"], restaurant.widget_secret)
        assert (claims.sub, claims.name, claims.restrictions) == (
            customer.external_id,
            customer.name,
            list(customer.restrictions),
        )


def test_config_never_carries_secrets(db_session: Session, store: DishIndexStore) -> None:
    restaurant = seed_restaurant(db_session, store)

    script = render_demo_config(restaurant, "http://localhost:8000")

    assert "rk_sec_" not in script
    assert restaurant.widget_secret not in script
    assert TEST_ADMIN_API_KEY not in script


def test_a_generated_token_opens_a_session_and_creates_the_customer(
    app, session_factory, store: DishIndexStore
) -> None:
    with session_factory() as db:
        restaurant = seed_restaurant(db, store)
        config = parse_config(render_demo_config(restaurant, "http://localhost:8000"))
    browser = TestClient(app, headers={"Origin": "http://localhost:8030"})

    response = browser.post(
        "/widget/sessions",
        json={"restaurant_key": config["restaurantKey"], "customer_token": config["customers"][1]["token"]},
    )

    assert response.status_code == 201
    assert response.json()["user"] == {"name": "Bruno", "restrictions": ["alergia a amendoim"], "is_guest": False}
