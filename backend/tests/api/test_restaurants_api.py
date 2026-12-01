import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from models import Restaurant


def test_create_restaurant(client: TestClient) -> None:
    """Cenário "Restaurante criado": 201 com o id gerado e o nome informado."""
    response = client.post("/restaurants", json={"name": "Cantina da Praça"})

    assert response.status_code == 201
    body = response.json()
    assert isinstance(body["id"], int)
    assert body["name"] == "Cantina da Praça"


@pytest.mark.parametrize("name", ["", "   "])
def test_create_restaurant_with_blank_name(client: TestClient, db_session: Session, name: str) -> None:
    """Cenário "Nome vazio": 422 e nenhum restaurante criado."""
    response = client.post("/restaurants", json={"name": name})

    assert response.status_code == 422
    assert db_session.scalar(select(func.count()).select_from(Restaurant)) == 0


def test_validation_message_is_in_portuguese(client: TestClient) -> None:
    """A mensagem do 422 chega ao cliente da API em português."""
    response = client.post("/restaurants", json={})

    assert response.json()["detail"][0]["msg"] == "Campo obrigatório."
