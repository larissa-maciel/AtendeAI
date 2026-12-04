from typing import Annotated

from pydantic import AfterValidator, StringConstraints

MAX_RESTRICTIONS = 20
MAX_RESTRICTION_LENGTH = 100

DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
ExternalId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)]
MessageContent = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


def normalize_restrictions(values: list[str]) -> list[str]:
    """Limpa e valida a lista de restrições alimentares de um cliente.

    Remove os espaços das pontas, rejeita item vazio ou longo demais e guarda
    uma única vez os itens repetidos, sem diferenciar maiúsculas de minúsculas,
    mantendo a primeira grafia enviada.
    """
    if len(values) > MAX_RESTRICTIONS:
        raise ValueError(f"Informe no máximo {MAX_RESTRICTIONS} restrições.")
    normalized: list[str] = []
    seen: set[str] = set()
    for value in values:
        item = value.strip()
        if not item:
            raise ValueError("As restrições não podem ter itens vazios.")
        if len(item) > MAX_RESTRICTION_LENGTH:
            raise ValueError(
                f"Cada restrição pode ter no máximo {MAX_RESTRICTION_LENGTH} caracteres."
            )
        key = item.casefold()
        if key not in seen:
            seen.add(key)
            normalized.append(item)
    return normalized


Restrictions = Annotated[list[str], AfterValidator(normalize_restrictions)]
