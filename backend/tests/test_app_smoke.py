from fastapi.testclient import TestClient


def test_unknown_route_returns_404(client: TestClient) -> None:
    """A aplicação sobe nos testes e responde 404 para uma rota inexistente."""
    response = client.get("/rota-inexistente")

    assert response.status_code == 404
