import unicodedata


def normalize_name(text: str) -> str:
    """Normaliza um nome de prato para comparação: sem acento, sem caixa e sem espaços repetidos.

    O extrator devolve os nomes como aparecem na resposta, e o cardápio os guarda
    como foram cadastrados; a comparação só tem sentido depois dessa
    normalização.
    """
    decomposed = unicodedata.normalize("NFKD", text)
    without_accents = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(without_accents.casefold().split())
