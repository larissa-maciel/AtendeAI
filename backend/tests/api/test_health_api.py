from fastapi.testclient import TestClient


def test_health_returns_ok(client: TestClient) -> None:
    """O endpoint de saúde responde 200 com o corpo `{"status": "ok"}`."""
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_is_documented_in_openapi(client: TestClient) -> None:
    """O endpoint aparece no contrato da API, com o schema de resposta."""
    spec = client.get("/openapi.json").json()

    operation = spec["paths"]["/health"]["get"]
    schema_ref = operation["responses"]["200"]["content"]["application/json"]["schema"]["$ref"]
    assert schema_ref.endswith("/HealthResponse")
