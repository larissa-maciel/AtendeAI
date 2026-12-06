from fastapi.testclient import TestClient
from httpx import Response

SITE = "http://localhost:8030"


def create_restaurant(client: TestClient, name: str = "Cantina da Nonna", origins: list[str] | None = None) -> dict:
    """Cadastra um restaurante pela rota de administração e devolve a resposta com as credenciais."""
    payload = {"name": name, "widget_allowed_origins": [SITE] if origins is None else origins}
    return client.post("/restaurants", json=payload).json()


def open_session(
    widget_client: TestClient, restaurant_key: str, customer_token: str | None = None, **headers: str
) -> Response:
    """Abre a sessão do widget, como convidado ou com o token do cliente logado."""
    body = {"restaurant_key": restaurant_key}
    if customer_token is not None:
        body["customer_token"] = customer_token
    return widget_client.post("/widget/sessions", json=body, headers=headers)


def session_token(widget_client: TestClient, restaurant_key: str, customer_token: str | None = None) -> str:
    """Abre a sessão do widget e devolve só o token dela."""
    return open_session(widget_client, restaurant_key, customer_token).json()["session_token"]


def bearer(token: str) -> dict[str, str]:
    """Header com a sessão do widget."""
    return {"Authorization": f"Bearer {token}"}
