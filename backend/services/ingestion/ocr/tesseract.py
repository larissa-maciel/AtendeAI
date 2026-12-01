import io
import math

import pytesseract
from PIL import Image, ImageOps, UnidentifiedImageError
from pytesseract import TesseractError, TesseractNotFoundError

from core.exceptions import MenuProcessingError, UnreadableMenuError

MIN_SIDE_PIXELS = 1600
MAX_PIXELS = 40_000_000


class TesseractMenuTextExtractor:
    """Extrai o texto das fotos com Pillow para tratar a imagem e Tesseract para ler."""

    def __init__(self, lang: str = "por", psm: int = 3) -> None:
        """Guarda o idioma e o modo de segmentação de página do Tesseract."""
        self.lang = lang
        self.psm = psm

    def extract(self, image_bytes: bytes) -> str:
        """Trata a imagem e devolve o texto lido pelo Tesseract.

        Levanta `UnreadableMenuError` (422) quando o arquivo não é uma imagem
        válida ou o Tesseract não consegue lê-lo, e `MenuProcessingError` (500)
        quando o Tesseract não está instalado no servidor.
        """
        image = self.prepare(self.open_image(image_bytes))
        try:
            text = pytesseract.image_to_string(image, lang=self.lang, config=f"--psm {self.psm}")
        except TesseractNotFoundError as error:
            raise MenuProcessingError(
                "O leitor de imagens (Tesseract) não está instalado no servidor."
            ) from error
        except TesseractError as error:
            raise UnreadableMenuError("Não foi possível ler o texto da imagem enviada.") from error
        return text.strip()

    @staticmethod
    def open_image(image_bytes: bytes) -> Image.Image:
        """Abre os bytes como imagem, respeitando a rotação gravada pela câmera."""
        try:
            image = Image.open(io.BytesIO(image_bytes))
            if image.width * image.height > MAX_PIXELS:
                raise UnreadableMenuError("Uma das imagens enviadas tem dimensões grandes demais.")
            image.load()
        except Image.DecompressionBombError as error:
            raise UnreadableMenuError("Uma das imagens enviadas tem dimensões grandes demais.") from error
        except (UnidentifiedImageError, OSError) as error:
            raise UnreadableMenuError("Uma das imagens enviadas está corrompida ou não é uma imagem.") from error
        return ImageOps.exif_transpose(image)

    @staticmethod
    def prepare(image: Image.Image) -> Image.Image:
        """Deixa a imagem mais fácil de ler: tons de cinza, contraste ajustado e tamanho mínimo.

        Fotos pequenas são ampliadas, porque o Tesseract erra muito com letras
        de poucos pixels de altura. A ampliação respeita o limite de pixels:
        uma imagem muito comprida e estreita não é esticada além disso.
        """
        gray = ImageOps.autocontrast(ImageOps.grayscale(image))
        shortest_side = min(gray.size)
        scale = min(MIN_SIDE_PIXELS / shortest_side, math.sqrt(MAX_PIXELS / (gray.width * gray.height)))
        if scale > 1:
            gray = gray.resize(
                (round(gray.width * scale), round(gray.height * scale)),
                Image.Resampling.LANCZOS,
            )
        return gray
