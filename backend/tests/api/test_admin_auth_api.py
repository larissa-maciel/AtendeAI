from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from core.admin_auth import INVALID_ADMIN_KEY_MESSAGE
from models import Restaurant
from routes.dependencies import get_ingestion_service
from tests.api.test_menu_api import image_bytes

WRONG_KEY = "chave-errada-que-nao-pode-voltar-na-resposta"


class Untouchable:
    """Ingestão falsa que registra qualquer uso: o OCR e o LLM do cardápio não podem ser alcançados sem a chave."""

    def __init__(self) -> None:
        """Começa sem nenhum uso registrado."""
        self.calls: list[Any] = []

    def ingest(self, *args: Any, **kwargs: Any) -> Any:
        """Registra a chamada à ingestão."""
        self.calls.append(args)
        raise AssertionError("A ingestão não deveria ser chamada sem a chave.")


@pytest.fixture
def untouchable(app: FastAPI) -> Untouchable:
    """Troca a ingestão do cardápio por uma dependência que acusa qualquer uso."""
    fake = Untouchable()
    app.dependency_overrides[get_ingestion_service] = lambda: fake
    return fake


def count_restaurants(session_factory: sessionmaker[Session]) -> int:
    """Quantidade de restaurantes gravados."""
    with session_factory() as session:
        return session.scalar(select(func.count()).select_from(Restaurant))


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("post", "/restaurants", {"name": "Cantina"}),
        ("put", "/restaurants/1/widget-origins", {"widget_allowed_origins": []}),
        ("get", "/restaurants/1/menu/dishes", None),
    ],
)
def test_every_restaurant_router_requires_the_key(
    anonymous_client: TestClient, untouchable: Untouchable, method: str, path: str, body: dict | None
) -> None:
    response = anonymous_client.request(method, path, json=body)

    assert response.status_code == 401
    assert response.json() == {"detail": INVALID_ADMIN_KEY_MESSAGE}
    assert untouchable.calls == []


def test_creating_a_restaurant_without_the_key_creates_nothing(
    anonymous_client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    response = anonymous_client.post("/restaurants", json={"name": "Cantina"})

    assert response.status_code == 401
    assert count_restaurants(session_factory) == 0


def test_wrong_key_is_never_echoed(anonymous_client: TestClient) -> None:
    response = anonymous_client.post("/restaurants", json={"name": "Cantina"}, headers={"X-API-Key": WRONG_KEY})

    assert response.status_code == 401
    assert WRONG_KEY not in response.text


def test_dishes_are_not_listed_with_the_wrong_key(client: TestClient, anonymous_client: TestClient) -> None:
    """Cenário "Listagem de pratos com a chave errada": 401 e nenhum prato devolvido."""
    restaurant_id = client.post("/restaurants", json={"name": "Cantina"}).json()["id"]

    response = anonymous_client.get(f"/restaurants/{restaurant_id}/menu/dishes", headers={"X-API-Key": WRONG_KEY})

    assert response.status_code == 401
    assert "items" not in response.json()


def test_menu_upload_without_the_key_never_reaches_the_ingestion(
    client: TestClient, anonymous_client: TestClient, untouchable: Untouchable
) -> None:
    restaurant_id = client.post("/restaurants", json={"name": "Cantina"}).json()["id"]

    response = anonymous_client.post(
        f"/restaurants/{restaurant_id}/menu",
        files=[("images", ("menu.png", image_bytes("PNG"), "image/png"))],
    )

    assert response.status_code == 401
    assert untouchable.calls == []
    assert client.get(f"/restaurants/{restaurant_id}/menu/dishes").json()["total"] == 0


def test_health_is_open(anonymous_client: TestClient) -> None:
    assert anonymous_client.get("/health").status_code == 200


def test_openapi_marks_only_the_restaurant_routes_as_protected(anonymous_client: TestClient) -> None:
    spec = anonymous_client.get("/openapi.json").json()

    scheme = spec["components"]["securitySchemes"]["AdminApiKey"]
    assert (scheme["type"], scheme["in"], scheme["name"]) == ("apiKey", "header", "X-API-Key")
    assert spec["paths"]["/restaurants"]["post"]["security"] == [{"AdminApiKey": []}]
    assert "security" not in spec["paths"]["/health"]["get"]
