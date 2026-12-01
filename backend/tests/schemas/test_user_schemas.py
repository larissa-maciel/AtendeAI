import pytest
from pydantic import ValidationError

from schemas import RestrictionsUpdateRequest, UserCreateRequest
from schemas.fields import normalize_restrictions


def test_restrictions_are_trimmed() -> None:
    """Os espaços das pontas de cada restrição são removidos."""
    assert normalize_restrictions(["  sem lactose  "]) == ["sem lactose"]


def test_repeated_restrictions_are_kept_once_ignoring_case() -> None:
    """Itens repetidos, sem diferenciar caixa, ficam uma vez só, com a primeira grafia."""
    assert normalize_restrictions(["Sem lactose", "sem lactose ", "vegano"]) == ["Sem lactose", "vegano"]


@pytest.mark.parametrize("item", ["", "   "])
def test_blank_restriction_is_rejected(item: str) -> None:
    """Restrição vazia ou só com espaços é rejeitada."""
    with pytest.raises(ValidationError):
        RestrictionsUpdateRequest(restrictions=[item])


def test_restriction_longer_than_100_characters_is_rejected() -> None:
    """Restrição com mais de 100 caracteres é rejeitada."""
    with pytest.raises(ValidationError):
        RestrictionsUpdateRequest(restrictions=["a" * 101])


def test_restriction_with_100_characters_is_accepted() -> None:
    """Restrição com exatamente 100 caracteres é aceita."""
    assert RestrictionsUpdateRequest(restrictions=["a" * 100]).restrictions == ["a" * 100]


def test_more_than_20_restrictions_are_rejected() -> None:
    """Mais de 20 restrições são rejeitadas."""
    with pytest.raises(ValidationError):
        RestrictionsUpdateRequest(restrictions=[f"item {index}" for index in range(21)])


def test_20_restrictions_are_accepted() -> None:
    """Exatamente 20 restrições são aceitas."""
    request = RestrictionsUpdateRequest(restrictions=[f"item {index}" for index in range(20)])

    assert len(request.restrictions) == 20


def test_user_without_restrictions_gets_empty_list() -> None:
    """O cadastro sem restrições resulta em lista vazia."""
    request = UserCreateRequest(external_id="cli-1", name="Ana")

    assert request.restrictions == []


@pytest.mark.parametrize("field", ["external_id", "name"])
def test_blank_identity_fields_are_rejected(field: str) -> None:
    """external_id e nome não podem ficar vazios."""
    data = {"external_id": "cli-1", "name": "Ana", field: "   "}

    with pytest.raises(ValidationError):
        UserCreateRequest(**data)
