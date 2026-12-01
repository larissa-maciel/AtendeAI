import io

import pytest

from core.exceptions import InvalidUploadError, PayloadTooLargeError, UnsupportedMediaTypeError
from core.settings import settings
from core.uploads import is_supported_image, read_menu_images


class FakeUpload:
    """Upload falso: só expõe o arquivo binário, como o `UploadFile` do FastAPI."""

    def __init__(self, data: bytes) -> None:
        """Guarda os bytes como um arquivo em memória."""
        self.file = io.BytesIO(data)


JPEG = b"\xff\xd8\xff\xe0" + b"0" * 20
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"0" * 20
WAV = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"0" * 20


@pytest.mark.parametrize("data", [JPEG, PNG, WEBP])
def test_supported_images_are_recognized(data: bytes) -> None:
    """JPEG, PNG e WEBP são reconhecidos pelo conteúdo."""
    assert is_supported_image(data) is True


@pytest.mark.parametrize(
    "data",
    [WAV, b"%PDF-1.7", b"GIF89a", b"<svg xmlns='http://www.w3.org/2000/svg'/>", b"MZ\x90\x00", b"", b"\xff\xd8"],
)
def test_other_formats_are_not_recognized(data: bytes) -> None:
    """Outros formatos, inclusive um `RIFF` que não é WEBP e arquivos truncados, são recusados."""
    assert is_supported_image(data) is False


def test_read_menu_images_preserves_order() -> None:
    """Os bytes saem na mesma ordem em que os arquivos chegaram."""
    assert read_menu_images([FakeUpload(PNG), FakeUpload(JPEG), FakeUpload(WEBP)]) == [PNG, JPEG, WEBP]


def test_read_menu_images_without_files() -> None:
    """Lista vazia é recusada com 422."""
    with pytest.raises(InvalidUploadError):
        read_menu_images([])


def test_read_menu_images_reads_at_most_limit_plus_one_byte(monkeypatch: pytest.MonkeyPatch) -> None:
    """Um arquivo enorme não é carregado inteiro: a leitura para um byte depois do limite."""
    monkeypatch.setattr(settings, "menu_max_file_mb", 1)
    upload = FakeUpload(PNG + b"0" * (5 * 1024 * 1024))

    with pytest.raises(PayloadTooLargeError):
        read_menu_images([upload])

    assert upload.file.tell() == 1024 * 1024 + 1


def test_read_menu_images_rejects_unsupported_type() -> None:
    """Um arquivo de tipo não aceito é recusado com 415."""
    with pytest.raises(UnsupportedMediaTypeError):
        read_menu_images([FakeUpload(b"%PDF-1.4 conteudo")])
