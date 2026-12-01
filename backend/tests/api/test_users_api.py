import pytest
from fastapi.testclient import TestClient


def create_restaurant(client: TestClient, name: str = "Cantina") -> int:
    """Cadastra um restaurante pela API e devolve o id."""
    return client.post("/restaurants", json={"name": name}).json()["id"]


def create_user(client: TestClient, restaurant_id: int, **fields: object):
    """Cadastra um cliente pela API, com valores padrão para os campos não informados."""
    payload = {"external_id": "cli-42", "name": "Ana", **fields}
    return client.post(f"/restaurants/{restaurant_id}/users", json=payload)


@pytest.fixture
def restaurant_id(client: TestClient) -> int:
    """Restaurante já cadastrado para os testes de cliente."""
    return create_restaurant(client)


def test_create_user_with_restrictions(client: TestClient, restaurant_id: int) -> None:
    """Cenário "Usuário criado com restrições"."""
    response = create_user(client, restaurant_id, restrictions=["alergia a amendoim", "sem lactose"])

    assert response.status_code == 201
    assert response.json() == {
        "restaurant_id": restaurant_id,
        "external_id": "cli-42",
        "name": "Ana",
        "restrictions": ["alergia a amendoim", "sem lactose"],
    }


def test_create_user_without_restrictions(client: TestClient, restaurant_id: int) -> None:
    """Cenário "Usuário sem restrições"."""
    response = create_user(client, restaurant_id)

    assert response.status_code == 201
    assert response.json()["restrictions"] == []


def test_create_user_in_missing_restaurant(client: TestClient) -> None:
    """Cenário "Restaurante inexistente"."""
    response = create_user(client, 999)

    assert response.status_code == 404
    assert response.json()["detail"] == "Restaurante não encontrado."


def test_duplicated_external_id_in_same_restaurant(client: TestClient, restaurant_id: int) -> None:
    """Cenário "Duplicado no mesmo restaurante": 409 e o cliente existente não muda."""
    create_user(client, restaurant_id, name="Ana")

    response = create_user(client, restaurant_id, name="Outra pessoa")

    assert response.status_code == 409
    assert client.get(f"/restaurants/{restaurant_id}/users/cli-42").json()["name"] == "Ana"


def test_same_external_id_in_another_restaurant(client: TestClient, restaurant_id: int) -> None:
    """Cenário "Mesmo id em restaurantes diferentes"."""
    other_restaurant_id = create_restaurant(client, "Bistrô")
    create_user(client, restaurant_id, name="Ana", restrictions=["vegano"])

    response = create_user(client, other_restaurant_id, name="Bia")

    assert response.status_code == 201
    assert client.get(f"/restaurants/{restaurant_id}/users/cli-42").json()["restrictions"] == ["vegano"]
    assert client.get(f"/restaurants/{other_restaurant_id}/users/cli-42").json()["restrictions"] == []


@pytest.mark.parametrize("item", ["", "   "])
def test_blank_restriction(client: TestClient, restaurant_id: int, item: str) -> None:
    """Cenário "Item vazio", com a mensagem em português."""
    response = create_user(client, restaurant_id, restrictions=[item])

    assert response.status_code == 422
    assert response.json()["detail"][0]["msg"] == "As restrições não podem ter itens vazios."


def test_too_many_restrictions(client: TestClient, restaurant_id: int) -> None:
    """Cenário "Limite de itens"."""
    response = create_user(client, restaurant_id, restrictions=[f"item {i}" for i in range(21)])

    assert response.status_code == 422


def test_repeated_restrictions(client: TestClient, restaurant_id: int) -> None:
    """Cenário "Itens repetidos"."""
    response = create_user(client, restaurant_id, restrictions=["Sem lactose", "sem lactose "])

    assert response.json()["restrictions"] == ["Sem lactose"]


def test_get_user(client: TestClient, restaurant_id: int) -> None:
    """Cenário "Usuário encontrado"."""
    create_user(client, restaurant_id, restrictions=["vegano"])

    response = client.get(f"/restaurants/{restaurant_id}/users/cli-42")

    assert response.status_code == 200
    assert response.json()["restrictions"] == ["vegano"]


def test_get_missing_user(client: TestClient, restaurant_id: int) -> None:
    """Cenário "Usuário inexistente"."""
    response = client.get(f"/restaurants/{restaurant_id}/users/nao-existe")

    assert response.status_code == 404


def test_replace_restrictions(client: TestClient, restaurant_id: int) -> None:
    """Cenário "Restrições substituídas"."""
    create_user(client, restaurant_id, restrictions=["sem lactose"])

    response = client.put(
        f"/restaurants/{restaurant_id}/users/cli-42/restrictions",
        json={"restrictions": ["vegetariano"]},
    )

    assert response.status_code == 200
    assert response.json()["restrictions"] == ["vegetariano"]
    assert client.get(f"/restaurants/{restaurant_id}/users/cli-42").json()["restrictions"] == ["vegetariano"]


def test_clear_restrictions(client: TestClient, restaurant_id: int) -> None:
    """Cenário "Restrições removidas"."""
    create_user(client, restaurant_id, restrictions=["sem lactose"])

    response = client.put(
        f"/restaurants/{restaurant_id}/users/cli-42/restrictions",
        json={"restrictions": []},
    )

    assert response.json()["restrictions"] == []


def test_replace_restrictions_applies_format_rules(client: TestClient, restaurant_id: int) -> None:
    """A atualização aplica as mesmas regras de formato do cadastro."""
    create_user(client, restaurant_id)

    response = client.put(
        f"/restaurants/{restaurant_id}/users/cli-42/restrictions",
        json={"restrictions": ["  "]},
    )

    assert response.status_code == 422


def test_user_from_another_restaurant_is_not_found(client: TestClient, restaurant_id: int) -> None:
    """Cenário "Usuário de outro restaurante": 404 sem revelar que ele existe."""
    other_restaurant_id = create_restaurant(client, "Bistrô")
    create_user(client, other_restaurant_id, external_id="cli-7")

    get_response = client.get(f"/restaurants/{restaurant_id}/users/cli-7")
    put_response = client.put(
        f"/restaurants/{restaurant_id}/users/cli-7/restrictions",
        json={"restrictions": ["vegano"]},
    )

    assert get_response.status_code == 404
    assert get_response.json()["detail"] == "Usuário não encontrado."
    assert put_response.status_code == 404
    assert client.get(f"/restaurants/{other_restaurant_id}/users/cli-7").json()["restrictions"] == []
