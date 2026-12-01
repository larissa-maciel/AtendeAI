from typing import BinaryIO, Protocol

from core.exceptions import InvalidUploadError, PayloadTooLargeError, UnsupportedMediaTypeError
from core.settings import settings

JPEG_SIGNATURE = b"\xff\xd8\xff"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class UploadedFile(Protocol):
    """O que o upload do FastAPI expõe e que esta validação usa: um arquivo binário legível."""

    file: BinaryIO


def is_supported_image(data: bytes) -> bool:
    """Indica se os bytes começam como JPEG, PNG ou WEBP.

    O tipo é decidido pelo conteúdo, não pelo `Content-Type` que o cliente
    declarou, já que o cabeçalho é livre para quem envia e não prova nada.
    """
    if data.startswith(JPEG_SIGNATURE) or data.startswith(PNG_SIGNATURE):
        return True
    return data[:4] == b"RIFF" and data[8:12] == b"WEBP"


def read_menu_images(uploads: list[UploadedFile]) -> list[bytes]:
    """Valida o envio do cardápio e devolve os bytes de cada imagem, na ordem recebida.

    Tudo é conferido antes de qualquer processamento: quantidade de arquivos,
    tamanho de cada um e tipo. Cada arquivo é lido com um byte a mais que o
    limite, o bastante para saber se passou sem carregar um arquivo enorme.
    Levanta `InvalidUploadError` (422), `PayloadTooLargeError` (413) ou
    `UnsupportedMediaTypeError` (415).
    """
    if not uploads:
        raise InvalidUploadError("Envie ao menos uma imagem do cardápio.")
    if len(uploads) > settings.menu_max_files:
        raise InvalidUploadError(f"Envie no máximo {settings.menu_max_files} imagens por vez.")
    images: list[bytes] = []
    limit = settings.menu_max_file_bytes
    for upload in uploads:
        data = upload.file.read(limit + 1)
        if len(data) > limit:
            raise PayloadTooLargeError(
                f"Cada imagem pode ter no máximo {settings.menu_max_file_mb} MB."
            )
        if not is_supported_image(data):
            raise UnsupportedMediaTypeError("Envie imagens nos formatos JPEG, PNG ou WEBP.")
        images.append(data)
    return images
