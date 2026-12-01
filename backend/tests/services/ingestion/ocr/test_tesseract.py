import io
import shutil

import pytest
import pytesseract
from PIL import Image, ImageDraw, ImageFont
from pytesseract import TesseractError, TesseractNotFoundError

from core.exceptions import MenuProcessingError, UnreadableMenuError
from services.ingestion.ocr import TesseractMenuTextExtractor
from services.ingestion.ocr.tesseract import MAX_PIXELS, MIN_SIDE_PIXELS

tesseract_installed = shutil.which("tesseract") is not None


def png_bytes(image: Image.Image) -> bytes:
    """Serializa a imagem em PNG."""
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def image_with_text(text: str) -> bytes:
    """Gera uma imagem branca com o texto em preto, grande o bastante para o OCR ler."""
    image = Image.new("RGB", (1800, 400), "white")
    draw = ImageDraw.Draw(image)
    draw.text((40, 120), text, fill="black", font=ImageFont.load_default(size=110))
    return png_bytes(image)


def test_prepare_returns_grayscale_image() -> None:
    """A imagem tratada sai em tons de cinza."""
    prepared = TesseractMenuTextExtractor.prepare(Image.new("RGB", (2000, 2000), "red"))

    assert prepared.mode == "L"


def test_prepare_upscales_small_images() -> None:
    """Imagem pequena é ampliada até o lado menor atingir o mínimo, mantendo a proporção."""
    prepared = TesseractMenuTextExtractor.prepare(Image.new("RGB", (400, 800), "white"))

    assert prepared.size == (MIN_SIDE_PIXELS, MIN_SIDE_PIXELS * 2)


def test_prepare_keeps_large_images() -> None:
    """Imagem que já é grande não é redimensionada."""
    prepared = TesseractMenuTextExtractor.prepare(Image.new("RGB", (2400, 3200), "white"))

    assert prepared.size == (2400, 3200)


def test_prepare_does_not_stretch_very_thin_images_beyond_pixel_limit() -> None:
    """Imagem muito comprida e estreita não é ampliada até estourar a memória."""
    prepared = TesseractMenuTextExtractor.prepare(Image.new("RGB", (10, 20000), "white"))

    assert prepared.width * prepared.height <= MAX_PIXELS * 1.01


def test_image_with_huge_dimensions_is_rejected_before_decoding() -> None:
    """Imagem pequena em bytes mas com bilhões de pixels é recusada antes de ser decodificada."""
    huge = Image.new("1", (30000, 30000), 1)
    data = png_bytes(huge)
    assert len(data) < 10 * 1024 * 1024

    with pytest.raises(UnreadableMenuError) as error:
        TesseractMenuTextExtractor.open_image(data)

    assert "grandes demais" in error.value.message


def test_invalid_bytes_raise_unreadable_menu_error() -> None:
    """Bytes que não são imagem são erro do arquivo enviado (422), com mensagem em português."""
    with pytest.raises(UnreadableMenuError) as error:
        TesseractMenuTextExtractor().extract(b"isto nao e uma imagem")

    assert "corrompida" in error.value.message


def test_missing_tesseract_raises_processing_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """Sem o Tesseract instalado, o erro explica o problema em vez de estourar uma exceção técnica."""

    def raise_not_found(*args: object, **kwargs: object) -> str:
        """Simula a ausência do binário do Tesseract."""
        raise TesseractNotFoundError()

    monkeypatch.setattr(pytesseract, "image_to_string", raise_not_found)

    with pytest.raises(MenuProcessingError) as error:
        TesseractMenuTextExtractor().extract(image_with_text("Risoto"))

    assert "Tesseract" in error.value.message


def test_tesseract_read_failure_is_unreadable_menu_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """Falha do Tesseract ao ler a imagem é tratada como imagem ilegível (422), não como erro interno."""

    def fail_reading(*args: object, **kwargs: object) -> str:
        """Simula o Tesseract rejeitando a imagem."""
        raise TesseractError(1, "Error reading image")

    monkeypatch.setattr(pytesseract, "image_to_string", fail_reading)

    with pytest.raises(UnreadableMenuError):
        TesseractMenuTextExtractor().extract(image_with_text("Risoto"))


def test_extract_passes_language_and_psm(monkeypatch: pytest.MonkeyPatch) -> None:
    """O idioma e o modo de página configurados chegam ao Tesseract."""
    captured: dict[str, object] = {}

    def fake_image_to_string(image: Image.Image, lang: str, config: str) -> str:
        """Registra os argumentos recebidos e devolve um texto com espaços nas pontas."""
        captured.update(lang=lang, config=config)
        return "  Pudim  \n"

    monkeypatch.setattr(pytesseract, "image_to_string", fake_image_to_string)

    text = TesseractMenuTextExtractor(lang="por", psm=6).extract(image_with_text("Pudim"))

    assert text == "Pudim"
    assert captured == {"lang": "por", "config": "--psm 6"}


@pytest.mark.skipif(not tesseract_installed, reason="Tesseract não está instalado")
def test_reads_text_from_generated_image() -> None:
    """Lê de verdade o texto de uma imagem gerada pelo Pillow."""
    text = TesseractMenuTextExtractor(lang="eng").extract(image_with_text("Risoto de cogumelos"))

    assert "Risoto" in text
    assert "cogumelos" in text
