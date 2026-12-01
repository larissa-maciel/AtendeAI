from fastapi.testclient import TestClient


def test_unknown_route_returns_404(client: TestClient) -> None:
    """A aplicação sobe nos testes e responde 404 para uma rota inexistente."""
    response = client.get("/rota-inexistente")

    assert response.status_code == 404


def test_flat_users_route_was_removed(client: TestClient) -> None:
    """O cadastro de usuário fora de um restaurante não existe mais na API."""
    paths = client.get("/openapi.json").json()["paths"]

    assert "/users" not in paths
