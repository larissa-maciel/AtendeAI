from typing import Protocol


class MenuTextExtractor(Protocol):
    """Lê o texto de uma foto de cardápio.

    Existe como interface para que o pipeline de ingestão não dependa do
    Tesseract: trocar por um modelo de visão no futuro não mexe no resto.
    """

    def extract(self, image_bytes: bytes) -> str:
        """Devolve o texto da imagem, ou string vazia se nada for legível."""
        ...
