from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from controllers.widget_session import INVALID_WIDGET_KEY_MESSAGE
from models import User
from services.widget import INVALID_CUSTOMER_TOKEN_MESSAGE, INVALID_SESSION_MESSAGE, ORIGIN_NOT_ALLOWED_MESSAGE
from tests.api.widget_helpers import bearer, create_restaurant, open_session
from tests.conftest import TEST_ADMIN_API_KEY, TEST_WIDGET_SESSION_SECRET
from tests.fakes import sign_customer_token


def users(session_factory: sessionmaker[Session]) -> list[User]:
    """Clientes gravados, na ordem de criação."""
    with session_factory() as session:
        return list(session.scalars(select(User).order_by(User.id)))


def count_users(session_factory: sessionmaker[Session]) -> int:
    """Quantidade de clientes gravados."""
    with session_factory() as session:
        return session.scalar(select(func.count()).select_from(User))


def test_first_visit_opens_a_guest_session(
    widget_client: TestClient, cantina: dict, session_factory: sessionmaker[Session]
) -> None:
    response = open_session(widget_client, cantina["widget_key"])

    body = response.json()
    assert response.status_code == 201
    assert body["restaurant_name"] == "Cantina da Nonna"
    assert body["user"] == {"name": "Visitante", "restrictions": [], "is_guest": True}
    assert body["session_token"]
    expires_at = datetime.fromisoformat(body["expires_at"])
    assert timedelta(days=6, hours=23) < expires_at - datetime.now(UTC) <= timedelta(days=7)
    (guest,) = users(session_factory)
    assert (guest.restaurant_id, guest.is_guest) == (cantina["id"], True)


def test_unknown_restaurant_key_creates_nothing(
    widget_client: TestClient, cantina: dict, session_factory: sessionmaker[Session]
) -> None:
    response = open_session(widget_client, "rk_pub_nao-existe")

    assert response.status_code == 401
    assert response.json() == {"detail": INVALID_WIDGET_KEY_MESSAGE}
    assert count_users(session_factory) == 0


@pytest.mark.parametrize("origin", [None, "http://outro-site.com", "null"])
def test_page_outside_the_allowed_origins_creates_nothing(
    app: FastAPI, cantina: dict, session_factory: sessionmaker[Session], origin: str | None
) -> None:
    browser = TestClient(app, headers={} if origin is None else {"Origin": origin})

    response = open_session(browser, cantina["widget_key"])

    assert response.status_code == 403
    assert response.json() == {"detail": ORIGIN_NOT_ALLOWED_MESSAGE}
    assert count_users(session_factory) == 0


def test_restaurant_without_origins_refuses_every_page(
    client: TestClient, widget_client: TestClient, session_factory: sessionmaker[Session]
) -> None:
    restaurant = create_restaurant(client, origins=[])

    response = open_session(widget_client, restaurant["widget_key"])

    assert response.status_code == 403
    assert count_users(session_factory) == 0


def test_logged_customer_is_created_and_then_updated_from_the_token(
    widget_client: TestClient, cantina: dict, session_factory: sessionmaker[Session]
) -> None:
    first = open_session(widget_client, cantina["widget_key"], sign_customer_token(cantina["widget_secret"]))
    second = open_session(
        widget_client,
        cantina["widget_key"],
        sign_customer_token(cantina["widget_secret"], restrictions=["sem lactose", "vegetariano"]),
    )

    assert first.status_code == second.status_code == 201
    assert first.json()["user"] == {"name": "Ana", "restrictions": ["sem lactose"], "is_guest": False}
    assert second.json()["user"]["restrictions"] == ["sem lactose", "vegetariano"]
    (ana,) = users(session_factory)
    assert (ana.external_id, ana.restrictions) == ("cli-ana", ["sem lactose", "vegetariano"])


def test_session_of_logged_customer_ends_with_the_restaurant_token(widget_client: TestClient, cantina: dict) -> None:
    token = sign_customer_token(cantina["widget_secret"], expires_in=timedelta(hours=1))

    body = open_session(widget_client, cantina["widget_key"], token).json()

    assert datetime.fromisoformat(body["expires_at"]) <= datetime.now(UTC) + timedelta(hours=1)


def refused_tokens(cantina: dict, other: dict, guest_external_id: str) -> dict[str, str]:
    """Tokens que a Cantina deve recusar, cada um por um motivo."""
    secret = cantina["widget_secret"]
    return {
        "assinatura de outro segredo": sign_customer_token("rk_sec_segredo-inventado-por-quem-forjou-o-token"),
        "token de outro restaurante": sign_customer_token(other["widget_secret"]),
        "expirado": sign_customer_token(secret, expires_in=timedelta(seconds=-1)),
        "sem validade": sign_customer_token(secret, omit=["exp"]),
        "restrições fora do formato": sign_customer_token(secret, restrictions=["sem lactose", ""]),
        "id de um convidado": sign_customer_token(secret, sub=guest_external_id, name="Intrusa"),
    }


def test_every_refused_token_gets_the_same_answer_and_changes_nothing(
    client: TestClient, widget_client: TestClient, cantina: dict, session_factory: sessionmaker[Session]
) -> None:
    other = create_restaurant(client, name="Bistrô")
    open_session(widget_client, cantina["widget_key"])
    (guest,) = users(session_factory)

    for reason, token in refused_tokens(cantina, other, guest.external_id).items():
        response = open_session(widget_client, cantina["widget_key"], token)

        assert response.status_code == 401, reason
        assert response.json() == {"detail": INVALID_CUSTOMER_TOKEN_MESSAGE}, reason

    (still_only_the_guest,) = users(session_factory)
    assert (still_only_the_guest.name, still_only_the_guest.restrictions) == ("Visitante", [])


def test_profile_reflects_the_restrictions_of_the_latest_token(widget_client: TestClient, cantina: dict) -> None:
    session = open_session(widget_client, cantina["widget_key"], sign_customer_token(cantina["widget_secret"])).json()
    open_session(widget_client, cantina["widget_key"], sign_customer_token(cantina["widget_secret"], restrictions=["vegetariano"]))

    response = widget_client.get("/widget/me", headers=bearer(session["session_token"]))

    assert response.status_code == 200
    assert response.json() == {
        "restaurant_name": "Cantina da Nonna",
        "user": {"name": "Ana", "restrictions": ["vegetariano"], "is_guest": False},
    }


def test_admin_key_does_not_replace_the_widget_session(widget_client: TestClient, client: TestClient) -> None:
    response = widget_client.get("/widget/me", headers={"X-API-Key": client.headers["X-API-Key"]})

    assert response.status_code == 401
    assert response.json() == {"detail": INVALID_SESSION_MESSAGE}


def test_tampered_session_is_refused(widget_client: TestClient, cantina: dict) -> None:
    token = open_session(widget_client, cantina["widget_key"]).json()["session_token"]
    header, payload, signature = token.split(".")

    response = widget_client.get("/widget/me", headers=bearer(f"{header}.{payload}x.{signature}"))

    assert response.status_code == 401


def test_session_used_from_another_page_is_refused(app: FastAPI, widget_client: TestClient, cantina: dict) -> None:
    token = open_session(widget_client, cantina["widget_key"]).json()["session_token"]
    other_page = TestClient(app, headers={"Origin": "http://outro-site.com"})

    response = other_page.get("/widget/me", headers=bearer(token))

    assert response.status_code == 403


def test_guest_replaces_its_restrictions(widget_client: TestClient, cantina: dict) -> None:
    token = open_session(widget_client, cantina["widget_key"]).json()["session_token"]

    response = widget_client.put(
        "/widget/me/restrictions",
        json={"restrictions": ["sem glúten", "alergia a amendoim", "Sem glúten "]},
        headers=bearer(token),
    )

    assert response.status_code == 200
    assert response.json()["user"]["restrictions"] == ["sem glúten", "alergia a amendoim"]
    assert widget_client.get("/widget/me", headers=bearer(token)).json()["user"]["restrictions"] == [
        "sem glúten",
        "alergia a amendoim",
    ]


@pytest.mark.parametrize("restrictions", [["sem glúten", ""], [f"restrição {number}" for number in range(21)]])
def test_invalid_guest_restrictions_change_nothing(
    widget_client: TestClient, cantina: dict, restrictions: list[str]
) -> None:
    token = open_session(widget_client, cantina["widget_key"]).json()["session_token"]
    widget_client.put("/widget/me/restrictions", json={"restrictions": ["vegano"]}, headers=bearer(token))

    response = widget_client.put("/widget/me/restrictions", json={"restrictions": restrictions}, headers=bearer(token))

    assert response.status_code == 422
    assert widget_client.get("/widget/me", headers=bearer(token)).json()["user"]["restrictions"] == ["vegano"]


def test_logged_customer_cannot_change_restrictions_through_the_chat(widget_client: TestClient, cantina: dict) -> None:
    token = open_session(widget_client, cantina["widget_key"], sign_customer_token(cantina["widget_secret"])).json()[
        "session_token"
    ]

    response = widget_client.put("/widget/me/restrictions", json={"restrictions": []}, headers=bearer(token))

    assert response.status_code == 403
    assert "cadastro no restaurante" in response.json()["detail"]
    assert widget_client.get("/widget/me", headers=bearer(token)).json()["user"]["restrictions"] == ["sem lactose"]


def test_refusals_never_expose_tokens_secrets_or_restrictions(
    client: TestClient, widget_client: TestClient, cantina: dict, caplog: pytest.LogCaptureFixture
) -> None:
    other = create_restaurant(client, name="Bistrô")
    forged = sign_customer_token(other["widget_secret"], sub="cli-maria", restrictions=["alergia a amendoim"])
    malformed = sign_customer_token(cantina["widget_secret"], sub="cli-maria", restrictions=["alergia a amendoim", ""])
    session = open_session(widget_client, cantina["widget_key"]).json()["session_token"]
    tampered_session = session[:-4] + "abcd"

    with caplog.at_level("INFO"):
        answers = [
            open_session(widget_client, cantina["widget_key"], forged),
            open_session(widget_client, cantina["widget_key"], malformed),
            widget_client.get("/widget/me", headers=bearer(tampered_session)),
            open_session(widget_client, "rk_pub_nao-existe", forged),
        ]

    assert [answer.status_code for answer in answers] == [401, 401, 401, 401]
    secrets = [forged, malformed, tampered_session, session, cantina["widget_secret"], other["widget_secret"]]
    secrets += [TEST_ADMIN_API_KEY, TEST_WIDGET_SESSION_SECRET]
    for secret in secrets:
        assert secret not in caplog.text
    for answer in answers:
        for exposed in [*secrets, "amendoim", "cli-maria"]:
            assert exposed not in answer.text


def test_same_external_id_in_two_restaurants_are_different_customers(
    client: TestClient, widget_client: TestClient, cantina: dict, session_factory: sessionmaker[Session]
) -> None:
    """Cenário "Mesmo id em restaurantes diferentes": cada restaurante ganha o próprio cliente `cli-42`."""
    bistro = create_restaurant(client, name="Bistrô")

    open_session(widget_client, cantina["widget_key"], sign_customer_token(cantina["widget_secret"], sub="cli-42"))
    open_session(
        widget_client,
        bistro["widget_key"],
        sign_customer_token(bistro["widget_secret"], sub="cli-42", restrictions=["vegano"]),
    )

    stored = {(user.restaurant_id, user.external_id): user.restrictions for user in users(session_factory)}
    assert stored == {(cantina["id"], "cli-42"): ["sem lactose"], (bistro["id"], "cli-42"): ["vegano"]}


def test_customer_of_another_restaurant_shares_nothing(
    client: TestClient, widget_client: TestClient, cantina: dict
) -> None:
    """Cenário "Usuário de outro restaurante": a `cli-7` do Bistrô não empresta restrições nem conversas à da Cantina."""
    bistro = create_restaurant(client, name="Bistrô")
    open_session(
        widget_client,
        bistro["widget_key"],
        sign_customer_token(bistro["widget_secret"], sub="cli-7", restrictions=["alergia a amendoim"]),
    )

    cantina_session = open_session(
        widget_client,
        cantina["widget_key"],
        sign_customer_token(cantina["widget_secret"], sub="cli-7", restrictions=["vegetariano"]),
    ).json()

    assert cantina_session["user"]["restrictions"] == ["vegetariano"]
    profile = widget_client.get("/widget/me", headers=bearer(cantina_session["session_token"])).json()
    assert profile["restaurant_name"] == "Cantina da Nonna"


def test_guest_can_clear_its_restrictions(widget_client: TestClient, cantina: dict) -> None:
    """Cenário "Restrições removidas": o convidado pode voltar a não ter nenhuma restrição."""
    token = open_session(widget_client, cantina["widget_key"]).json()["session_token"]
    widget_client.put("/widget/me/restrictions", json={"restrictions": ["vegano"]}, headers=bearer(token))

    response = widget_client.put("/widget/me/restrictions", json={"restrictions": []}, headers=bearer(token))

    assert response.json()["user"]["restrictions"] == []
