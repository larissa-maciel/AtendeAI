from typing import Annotated
from urllib.parse import urlsplit

from pydantic import AfterValidator, StringConstraints

MAX_RESTRICTIONS = 20
MAX_RESTRICTION_LENGTH = 100
MAX_WIDGET_ORIGINS = 20
MAX_ORIGIN_LENGTH = 200
DEFAULT_PORTS = {"http": 80, "https": 443}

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


def normalize_origin(value: str) -> str:
    """Reduz uma origem à forma que o navegador manda no header `Origin`: esquema, host e porta.

    Aceita só `http` e `https`, sem usuário, caminho, consulta ou fragmento; a
    barra final é tolerada e removida. Esquema e host ficam em minúsculas, e a
    porta padrão do esquema (80 ou 443) sai, porque o navegador a omite: sem
    isso, `https://cantina.com.br:443` nunca casaria com a origem real.
    """
    text = value.strip()
    if not text or len(text) > MAX_ORIGIN_LENGTH:
        raise ValueError(f"Informe a origem completa, como https://cantina.com.br, com até {MAX_ORIGIN_LENGTH} caracteres.")
    try:
        parts = urlsplit(text)
        port = parts.port
    except ValueError as error:
        raise ValueError("Origem inválida.") from error
    scheme = parts.scheme.lower()
    if scheme not in DEFAULT_PORTS:
        raise ValueError("A origem precisa começar com http:// ou https://.")
    if not parts.hostname or parts.username is not None or parts.password is not None:
        raise ValueError("Origem inválida.")
    if parts.path not in ("", "/") or parts.query or parts.fragment:
        raise ValueError(
            "A origem não pode ter caminho, consulta ou fragmento: use só esquema, host e porta, "
            "como https://cantina.com.br."
        )
    host = f"[{parts.hostname}]" if ":" in parts.hostname else parts.hostname
    if port is None or port == DEFAULT_PORTS[scheme]:
        return f"{scheme}://{host}"
    return f"{scheme}://{host}:{port}"


def normalize_origins(values: list[str]) -> list[str]:
    """Normaliza a lista de origens do widget, com no máximo 20 itens, guardando uma única vez as repetidas."""
    if len(values) > MAX_WIDGET_ORIGINS:
        raise ValueError(f"Informe no máximo {MAX_WIDGET_ORIGINS} origens.")
    normalized: list[str] = []
    for value in values:
        origin = normalize_origin(value)
        if origin not in normalized:
            normalized.append(origin)
    return normalized


WidgetOrigins = Annotated[list[str], AfterValidator(normalize_origins)]
