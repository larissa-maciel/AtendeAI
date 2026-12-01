import logging
from decimal import Decimal

from sqlalchemy.orm import Session

from core.exceptions import MenuProcessingError, UnreadableMenuError
from models import Dish
from repositories import DishRepository
from services.ingestion.ocr import MenuTextExtractor
from services.ingestion.rag import DishIndexStore
from services.ingestion.structuring import ExtractedDish, MenuStructurer

logger = logging.getLogger(__name__)

PAGE_SEPARATOR = "\n\n"
MAX_PRICE = Decimal("99999999.99")
CENTS = Decimal("0.01")

NOTHING_READ_MESSAGE = "Não foi possível ler nenhum texto nas imagens enviadas."
NO_DISH_MESSAGE = "Nenhum prato foi identificado no cardápio enviado."
SAVE_FAILED_MESSAGE = "Não foi possível salvar o cardápio. O cardápio anterior foi mantido."
SEARCH_NOT_UPDATED_MESSAGE = (
    "O cardápio foi salvo, mas a busca não foi atualizada. Envie o cardápio novamente."
)


def to_dish(position: int, extracted: ExtractedDish) -> Dish:
    """Converte o prato extraído pelo LLM no model gravado no banco.

    O preço chega como `float` e vira decimal com duas casas; valor que não
    cabe na coluna é tratado como ausente.
    """
    price: Decimal | None = None
    if extracted.price is not None:
        value = Decimal(str(extracted.price)).quantize(CENTS)
        price = value if value <= MAX_PRICE else None
    return Dish(
        position=position,
        name=extracted.name,
        description=extracted.description,
        ingredients=extracted.ingredients,
        price=price,
        category=extracted.category,
    )


class MenuIngestionService:
    """Transforma as fotos do cardápio nos pratos do restaurante e no índice de busca.

    O fluxo é OCR, estruturação por LLM, SQL e índice FAISS, e o resultado é
    tudo ou nada: se qualquer etapa falhar antes da troca, o cardápio anterior
    continua valendo, tanto na listagem quanto na busca. As etapas lentas (OCR
    e LLM) rodam antes de qualquer escrita, e só a troca em si segura o lock do
    restaurante.
    """

    def __init__(
        self,
        extractor: MenuTextExtractor,
        structurer: MenuStructurer,
        index_store: DishIndexStore,
    ) -> None:
        """Recebe as dependências por injeção, para trocá-las por versões falsas nos testes."""
        self.extractor = extractor
        self.structurer = structurer
        self.index_store = index_store

    def ingest(self, db: Session, restaurant_id: int, images: list[bytes]) -> list[Dish]:
        """Processa as imagens, na ordem recebida, e substitui o cardápio do restaurante.

        Levanta `UnreadableMenuError` (422) se nenhuma imagem tiver texto legível
        ou se nenhum prato for identificado, `LLMUnavailableError` (503) se a
        Groq falhar e `MenuProcessingError` (500) se a gravação falhar. Em todos
        os casos o cardápio anterior é mantido.
        """
        menu_text = self.read_pages(images)
        extracted = self.structurer.structure(menu_text)
        if not extracted:
            raise UnreadableMenuError(NO_DISH_MESSAGE)
        dishes = [to_dish(position, item) for position, item in enumerate(extracted)]
        return self.replace_menu(db, restaurant_id, dishes)

    def read_pages(self, images: list[bytes]) -> str:
        """Lê cada imagem e junta o texto das páginas que tinham algo legível, na ordem recebida."""
        pages = [self.extractor.extract(image) for image in images]
        readable = [page for page in pages if page]
        if not readable:
            raise UnreadableMenuError(NOTHING_READ_MESSAGE)
        return PAGE_SEPARATOR.join(readable)

    def replace_menu(self, db: Session, restaurant_id: int, dishes: list[Dish]) -> list[Dish]:
        """Troca o cardápio no SQL e no índice, de modo que uma falha não deixe nada pela metade.

        Ordem: o SQL é alterado e o índice novo é montado em preparação; só com
        os dois prontos o SQL é confirmado e o índice é publicado. Qualquer erro
        antes da confirmação desfaz o SQL e descarta o índice em preparação.

        Se a publicação falhar depois da confirmação (a troca de arquivo é um
        `os.replace` no mesmo diretório em que o índice acabou de ser gravado,
        então é muito improvável), a listagem já mostra o cardápio novo e a busca
        ainda usa o antigo até o próximo envio ou a reindexação.
        """
        with self.index_store.lock_for(restaurant_id):
            try:
                saved = DishRepository.replace_for_restaurant(db, restaurant_id, dishes)
                self.index_store.stage(restaurant_id, saved)
                db.commit()
            except Exception as error:
                db.rollback()
                self.index_store.discard(restaurant_id)
                logger.exception("Falha ao salvar o cardápio do restaurante %s", restaurant_id)
                raise MenuProcessingError(SAVE_FAILED_MESSAGE) from error
            try:
                self.index_store.publish(restaurant_id)
            except OSError as error:
                logger.exception("Falha ao publicar o índice do restaurante %s", restaurant_id)
                raise MenuProcessingError(SEARCH_NOT_UPDATED_MESSAGE) from error
        return DishRepository.list_all(db, restaurant_id)
