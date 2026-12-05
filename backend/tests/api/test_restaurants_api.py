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


def test_created_restaurant_carries_its_widget_credentials(client: TestClient) -> None:
    """O cadastro devolve a chave pública, o segredo e as origens, vazias quando não informadas."""
    body = client.post("/restaurants", json={"name": "Cantina da Praça"}).json()

    assert body["widget_key"].startswith("rk_pub_")
    assert body["widget_secret"].startswith("rk_sec_")
    assert body["widget_allowed_origins"] == []


def test_restaurant_created_with_widget_origins_stores_them_normalized(client: TestClient) -> None:
    """As origens informadas no cadastro são guardadas na forma que o navegador manda."""
    response = client.post(
        "/restaurants",
        json={"name": "Cantina da Praça", "widget_allowed_origins": ["https://CantinaDaPraca.com.br/"]},
    )

    assert response.status_code == 201
    assert response.json()["widget_allowed_origins"] == ["https://cantinadapraca.com.br"]


def test_each_restaurant_gets_its_own_credentials(client: TestClient) -> None:
    """Dois restaurantes nunca compartilham a chave nem o segredo do widget."""
    first = client.post("/restaurants", json={"name": "Cantina"}).json()
    second = client.post("/restaurants", json={"name": "Bistrô"}).json()

    assert first["widget_key"] != second["widget_key"]
    assert first["widget_secret"] != second["widget_secret"]


@pytest.mark.parametrize("origin", ["https://cantina.com.br/menu", "ftp://cantina.com.br"])
def test_invalid_widget_origin_creates_nothing(client: TestClient, db_session: Session, origin: str) -> None:
    """Origem com caminho ou com esquema que não é http nem https: 422 e nenhum restaurante criado."""
    response = client.post("/restaurants", json={"name": "Cantina", "widget_allowed_origins": [origin]})

    assert response.status_code == 422
    assert db_session.scalar(select(func.count()).select_from(Restaurant)) == 0


def test_widget_origins_are_replaced_without_exposing_the_secret(client: TestClient) -> None:
    """A lista inteira é substituída, e a resposta não traz o segredo do widget."""
    restaurant = client.post(
        "/restaurants", json={"name": "Cantina", "widget_allowed_origins": ["http://localhost:8030"]}
    ).json()

    response = client.put(
        f"/restaurants/{restaurant['id']}/widget-origins",
        json={"widget_allowed_origins": ["https://Cantina.com.br/"]},
    )

    assert response.status_code == 200
    assert response.json()["widget_allowed_origins"] == ["https://cantina.com.br"]
    assert "widget_secret" not in response.json()
    assert response.json()["widget_key"] == restaurant["widget_key"]


def test_widget_origin_with_a_path_keeps_the_current_origins(client: TestClient, db_session: Session) -> None:
    """Uma origem inválida na substituição responde 422 e não muda a lista atual."""
    restaurant = client.post(
        "/restaurants", json={"name": "Cantina", "widget_allowed_origins": ["http://localhost:8030"]}
    ).json()

    response = client.put(
        f"/restaurants/{restaurant['id']}/widget-origins",
        json={"widget_allowed_origins": ["https://cantina.com.br/cardapio"]},
    )

    assert response.status_code == 422
    stored = db_session.get(Restaurant, restaurant["id"])
    assert stored.widget_allowed_origins == ["http://localhost:8030"]


def test_widget_origins_can_be_emptied(client: TestClient) -> None:
    """A lista pode ficar vazia: nenhuma origem passa a ser aceita."""
    restaurant = client.post(
        "/restaurants", json={"name": "Cantina", "widget_allowed_origins": ["http://localhost:8030"]}
    ).json()

    response = client.put(f"/restaurants/{restaurant['id']}/widget-origins", json={"widget_allowed_origins": []})

    assert response.json()["widget_allowed_origins"] == []


def test_widget_origins_of_missing_restaurant(client: TestClient) -> None:
    """Restaurante inexistente: 404."""
    response = client.put("/restaurants/999/widget-origins", json={"widget_allowed_origins": []})

    assert response.status_code == 404
