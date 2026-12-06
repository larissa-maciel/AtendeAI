import pytest
from pydantic import ValidationError

from schemas import RestaurantCreateRequest, WidgetOriginsUpdateRequest
from schemas.fields import normalize_origin


@pytest.mark.parametrize(
    ("typed", "stored"),
    [
        ("https://Cantina.com.br/", "https://cantina.com.br"),
        ("  https://cantina.com.br  ", "https://cantina.com.br"),
        ("https://cantina.com.br:443", "https://cantina.com.br"),
        ("http://cantina.com.br:80", "http://cantina.com.br"),
        ("http://localhost:8030", "http://localhost:8030"),
        ("HTTP://LOCALHOST:8030/", "http://localhost:8030"),
    ],
)
def test_origin_is_stored_as_the_browser_sends_it(typed: str, stored: str) -> None:
    assert normalize_origin(typed) == stored


@pytest.mark.parametrize(
    "typed",
    [
        "https://cantina.com.br/cardapio",
        "https://cantina.com.br/?mesa=3",
        "https://cantina.com.br/#topo",
        "ftp://cantina.com.br",
        "cantina.com.br",
        "https://ana:senha@cantina.com.br",
        "https://cantina.com.br:porta",
        "",
    ],
)
def test_anything_that_is_not_an_origin_is_refused(typed: str) -> None:
    with pytest.raises(ValidationError):
        WidgetOriginsUpdateRequest(widget_allowed_origins=[typed])


def test_repeated_origins_are_stored_once() -> None:
    request = WidgetOriginsUpdateRequest(
        widget_allowed_origins=["https://cantina.com.br", "https://Cantina.com.br/", "http://localhost:8030"]
    )

    assert request.widget_allowed_origins == ["https://cantina.com.br", "http://localhost:8030"]


def test_more_than_twenty_origins_are_refused() -> None:
    origins = [f"https://loja{number}.cantina.com.br" for number in range(21)]

    with pytest.raises(ValidationError):
        WidgetOriginsUpdateRequest(widget_allowed_origins=origins)


def test_origins_are_optional_when_creating_a_restaurant() -> None:
    assert RestaurantCreateRequest(name="Cantina").widget_allowed_origins == []
