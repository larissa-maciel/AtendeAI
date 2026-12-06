import pytest

from services.widget import is_origin_allowed

ALLOWED = ["http://localhost:8030", "https://cantina.com.br"]


@pytest.mark.parametrize("origin", ["http://localhost:8030", "https://cantina.com.br", "HTTPS://Cantina.com.br:443"])
def test_listed_origin_is_allowed(origin: str) -> None:
    assert is_origin_allowed(origin, ALLOWED)


@pytest.mark.parametrize(
    "origin",
    [None, "", "null", "http://outro-site.com", "http://localhost:8031", "https://cantina.com.br.outro-site.com"],
)
def test_other_origins_are_refused(origin: str | None) -> None:
    assert not is_origin_allowed(origin, ALLOWED)


def test_restaurant_without_origins_refuses_everything() -> None:
    assert not is_origin_allowed("http://localhost:8030", [])
