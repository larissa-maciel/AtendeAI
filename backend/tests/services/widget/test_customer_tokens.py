from datetime import timedelta

import jwt
import pytest

from core.exceptions import UnauthorizedError
from services.widget import INVALID_CUSTOMER_TOKEN_MESSAGE, verify_customer_token
from tests.fakes import sign_customer_token

SECRET = "rk_sec_segredo-do-widget-da-cantina-para-os-testes"
OTHER_SECRET = "rk_sec_segredo-do-widget-de-outro-restaurante-xyz"


def assert_refused(token: str, secret: str = SECRET) -> None:
    """O token é recusado com `401` e a mensagem fixa."""
    with pytest.raises(UnauthorizedError) as error:
        verify_customer_token(token, secret)
    assert error.value.message == INVALID_CUSTOMER_TOKEN_MESSAGE


def test_valid_token_returns_the_customer_from_the_restaurant() -> None:
    token = sign_customer_token(SECRET, sub="cli-ana", name=" Ana ", restrictions=["Sem lactose", "sem lactose "])

    claims = verify_customer_token(token, SECRET)

    assert (claims.sub, claims.name, claims.restrictions) == ("cli-ana", "Ana", ["Sem lactose"])


def test_tampered_token_is_refused() -> None:
    header, payload, signature = sign_customer_token(SECRET).split(".")
    forged = sign_customer_token(SECRET, restrictions=[]).split(".")[1]

    assert_refused(f"{header}.{forged}.{signature}")
    assert payload != forged


def test_token_signed_by_another_restaurant_is_refused() -> None:
    assert_refused(sign_customer_token(OTHER_SECRET))


def test_expired_token_is_refused() -> None:
    assert_refused(sign_customer_token(SECRET, expires_in=timedelta(seconds=-1)))


def test_token_without_expiration_is_refused() -> None:
    assert_refused(sign_customer_token(SECRET, omit=["exp"]))


def test_unsigned_token_is_refused() -> None:
    unsigned = jwt.encode({"sub": "cli-ana", "name": "Ana", "restrictions": [], "exp": 9999999999}, None, algorithm="none")

    assert_refused(unsigned)


@pytest.mark.parametrize(
    "claims",
    [
        {"restrictions": [f"restrição {number}" for number in range(21)]},
        {"restrictions": ["sem lactose", "   "]},
        {"omit": ["restrictions"]},
        {"name": "   "},
        {"omit": ["name"]},
        {"omit": ["sub"]},
    ],
)
def test_customer_data_out_of_format_is_refused(claims: dict) -> None:
    assert_refused(sign_customer_token(SECRET, **claims))


def test_refusal_reason_is_logged_without_the_token(caplog: pytest.LogCaptureFixture) -> None:
    token = sign_customer_token(SECRET, restrictions=["alergia a amendoim", ""])

    with caplog.at_level("INFO"), pytest.raises(UnauthorizedError):
        verify_customer_token(token, SECRET)

    assert "invalid claims ['restrictions']" in caplog.text
    assert token not in caplog.text
    assert "amendoim" not in caplog.text
