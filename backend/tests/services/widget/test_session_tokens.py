from datetime import UTC, datetime, timedelta

import jwt
import pytest

from core.exceptions import UnauthorizedError
from services.widget import INVALID_SESSION_MESSAGE, SessionClaims, WidgetSessionSigner

SECRET = "segredo-das-sessoes-do-widget-para-os-testes-0123"
NOW = datetime(2026, 12, 5, 18, 0, tzinfo=UTC)


def assert_refused(signer: WidgetSessionSigner, token: str) -> None:
    """A sessão é recusada com `401` e a mensagem fixa."""
    with pytest.raises(UnauthorizedError) as error:
        signer.verify(token)
    assert error.value.message == INVALID_SESSION_MESSAGE


def test_session_carries_restaurant_and_customer() -> None:
    signer = WidgetSessionSigner(SECRET)

    session = signer.issue(restaurant_id=3, user_id=41)

    assert signer.verify(session.token) == SessionClaims(restaurant_id=3, user_id=41)


def test_session_lasts_at_most_seven_days() -> None:
    session = WidgetSessionSigner(SECRET).issue(3, 41, now=NOW)

    assert session.expires_at == NOW + timedelta(days=7)


def test_session_of_identified_customer_ends_with_the_restaurant_token() -> None:
    token_expiration = NOW + timedelta(hours=1)

    session = WidgetSessionSigner(SECRET).issue(3, 41, not_after=token_expiration, now=NOW)

    assert session.expires_at == token_expiration


def test_tampered_session_is_refused() -> None:
    signer = WidgetSessionSigner(SECRET)
    header, _, signature = signer.issue(3, 41).token.split(".")
    other_customer = signer.issue(3, 99).token.split(".")[1]

    assert_refused(signer, f"{header}.{other_customer}.{signature}")


def test_expired_session_is_refused() -> None:
    signer = WidgetSessionSigner(SECRET)
    old = signer.issue(3, 41, now=datetime.now(UTC) - timedelta(days=8))

    assert_refused(signer, old.token)


def test_session_signed_with_another_secret_is_refused() -> None:
    other = WidgetSessionSigner("outro-segredo-das-sessoes-com-32-caracteres-ou-mais")

    assert_refused(WidgetSessionSigner(SECRET), other.issue(3, 41).token)


def test_token_that_is_not_a_widget_session_is_refused() -> None:
    not_a_session = jwt.encode({"rid": 3, "uid": 41, "exp": 9999999999}, SECRET, algorithm="HS256")

    assert_refused(WidgetSessionSigner(SECRET), not_a_session)
