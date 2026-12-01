import threading
from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from groq import APIConnectionError
from langchain_core.runnables import RunnableLambda
from sqlalchemy.orm import Session

from core.exceptions import LLMUnavailableError, MenuProcessingError, UnreadableMenuError
from models import Restaurant
from repositories import DishRepository, RestaurantRepository
from services.ingestion.menu_ingestion import MenuIngestionService, to_dish
from services.ingestion.rag import DishIndexStore
from services.ingestion.structuring import ExtractedDish, MenuExtraction, MenuStructurer
from tests.fakes import FailingEmbeddings, KeywordEmbeddings


class TextAsBytesExtractor:
    """OCR falso: trata os bytes da "imagem" como o próprio texto lido da página."""

    def extract(self, image_bytes: bytes) -> str:
        """Devolve os bytes decodificados como texto."""
        return image_bytes.decode()


def structurer_returning(*names: str, seen: list[str] | None = None) -> MenuStructurer:
    """Estruturador com LLM falso que devolve um prato por nome e guarda o texto recebido."""

    def respond(messages: list) -> MenuExtraction:
        """Registra o texto do cardápio e devolve os pratos combinados."""
        if seen is not None:
            seen.append(messages[1].content)
        return MenuExtraction(dishes=[ExtractedDish(name=name, ingredients=[name.lower()]) for name in names])

    return MenuStructurer(RunnableLambda(respond))


@pytest.fixture
def restaurant_id(db_session: Session) -> int:
    """Restaurante criado para os testes."""
    restaurant = RestaurantRepository.add(db_session, Restaurant(name="Cantina"))
    db_session.commit()
    return restaurant.id


@pytest.fixture
def store(tmp_path: Path) -> DishIndexStore:
    """Armazenamento de índices temporário, com embeddings falsos por palavra-chave."""
    return DishIndexStore(tmp_path, KeywordEmbeddings())


def make_service(store: DishIndexStore, structurer: MenuStructurer) -> MenuIngestionService:
    """Monta o serviço com OCR falso e as dependências recebidas."""
    return MenuIngestionService(TextAsBytesExtractor(), structurer, store)


def menu_names(db: Session, restaurant_id: int) -> list[str]:
    """Nomes dos pratos gravados no SQL, na ordem do cardápio."""
    return [dish.name for dish in DishRepository.list_all(db, restaurant_id)]


def searched_names(db: Session, store: DishIndexStore, restaurant_id: int, query: str) -> list[str]:
    """Nomes dos pratos que a busca encontra, resolvidos pelo SQL como o assistente fará."""
    ids = [hit.dish_id for hit in store.search(restaurant_id, query, k=10)]
    return [dish.name for dish in DishRepository.get_many(db, restaurant_id, ids)]


def test_ingest_saves_dishes_in_order_and_makes_them_searchable(
    db_session: Session, store: DishIndexStore, restaurant_id: int
) -> None:
    """O cardápio novo vai para o SQL, na ordem, e a busca já o encontra."""
    service = make_service(store, structurer_returning("Risoto cogumelos", "Lasanha massa", "Pudim doce"))

    dishes = service.ingest(db_session, restaurant_id, [b"pagina um"])

    assert [dish.name for dish in dishes] == ["Risoto cogumelos", "Lasanha massa", "Pudim doce"]
    assert [dish.position for dish in dishes] == [0, 1, 2]
    assert searched_names(db_session, store, restaurant_id, "risoto")[0] == "Risoto cogumelos"


def test_new_menu_replaces_previous_one_in_sql_and_search(
    db_session: Session, store: DishIndexStore, restaurant_id: int
) -> None:
    """Cenário "Cardápio trocado": os pratos antigos somem da listagem e da busca."""
    make_service(store, structurer_returning("Risoto cogumelos", "Pudim doce")).ingest(
        db_session, restaurant_id, [b"antigo"]
    )

    make_service(store, structurer_returning("Salmão")).ingest(db_session, restaurant_id, [b"novo"])

    assert menu_names(db_session, restaurant_id) == ["Salmão"]
    assert searched_names(db_session, store, restaurant_id, "risoto cogumelos") == ["Salmão"]


def test_resending_same_images_does_not_duplicate_dishes(
    db_session: Session, store: DishIndexStore, restaurant_id: int
) -> None:
    """Cenário "Reenvio": o mesmo envio duas vezes deixa um único exemplar de cada prato."""
    service = make_service(store, structurer_returning("Risoto cogumelos", "Pudim doce"))

    service.ingest(db_session, restaurant_id, [b"pagina"])
    service.ingest(db_session, restaurant_id, [b"pagina"])

    assert menu_names(db_session, restaurant_id) == ["Risoto cogumelos", "Pudim doce"]
    assert DishRepository.count(db_session, restaurant_id) == 2
    assert len(store.search(restaurant_id, "doce", k=10)) == 2


def test_pages_are_read_in_the_order_received(
    db_session: Session, store: DishIndexStore, restaurant_id: int
) -> None:
    """O texto das páginas chega ao LLM na mesma ordem em que as imagens foram enviadas."""
    seen: list[str] = []
    service = make_service(store, structurer_returning("Pudim", seen=seen))

    service.ingest(db_session, restaurant_id, [b"primeira pagina", b"segunda pagina", b"terceira pagina"])

    text = seen[0]
    assert text.index("primeira") < text.index("segunda") < text.index("terceira")


def test_blank_pages_are_skipped(db_session: Session, store: DishIndexStore, restaurant_id: int) -> None:
    """Uma página sem texto legível não impede o processamento das outras."""
    seen: list[str] = []
    service = make_service(store, structurer_returning("Pudim", seen=seen))

    service.ingest(db_session, restaurant_id, [b"   ".strip(), b"pagina com texto"])

    assert "pagina com texto" in seen[0]


def test_no_readable_text_keeps_previous_menu(
    db_session: Session, store: DishIndexStore, restaurant_id: int
) -> None:
    """Cenário "Imagem ilegível": 422 e o cardápio anterior continua no SQL e na busca."""
    make_service(store, structurer_returning("Risoto cogumelos")).ingest(db_session, restaurant_id, [b"antigo"])

    with pytest.raises(UnreadableMenuError) as error:
        make_service(store, structurer_returning("Salmão")).ingest(db_session, restaurant_id, [b"", b""])

    assert "ler nenhum texto" in error.value.message
    assert menu_names(db_session, restaurant_id) == ["Risoto cogumelos"]
    assert searched_names(db_session, store, restaurant_id, "risoto") == ["Risoto cogumelos"]


def test_no_dish_identified_keeps_previous_menu(
    db_session: Session, store: DishIndexStore, restaurant_id: int
) -> None:
    """Cenário "Nenhum prato identificado": 422 e o cardápio anterior continua valendo."""
    make_service(store, structurer_returning("Risoto cogumelos")).ingest(db_session, restaurant_id, [b"antigo"])

    with pytest.raises(UnreadableMenuError) as error:
        make_service(store, structurer_returning()).ingest(db_session, restaurant_id, [b"texto sem pratos"])

    assert "Nenhum prato" in error.value.message
    assert menu_names(db_session, restaurant_id) == ["Risoto cogumelos"]
    assert searched_names(db_session, store, restaurant_id, "risoto") == ["Risoto cogumelos"]


def test_index_failure_keeps_previous_menu_in_sql_and_search(
    db_session: Session, tmp_path: Path, restaurant_id: int
) -> None:
    """Cenário "Falha interna depois da extração": 500, e listagem e busca continuam com o cardápio anterior."""
    working = DishIndexStore(tmp_path, KeywordEmbeddings())
    make_service(working, structurer_returning("Risoto cogumelos")).ingest(db_session, restaurant_id, [b"antigo"])
    broken = DishIndexStore(tmp_path, FailingEmbeddings())

    with pytest.raises(MenuProcessingError) as error:
        make_service(broken, structurer_returning("Salmão")).ingest(db_session, restaurant_id, [b"novo"])

    assert "cardápio anterior foi mantido" in error.value.message
    assert menu_names(db_session, restaurant_id) == ["Risoto cogumelos"]
    assert searched_names(db_session, working, restaurant_id, "risoto") == ["Risoto cogumelos"]
    assert broken.staging_path(restaurant_id).exists() is False


def test_first_upload_failure_leaves_restaurant_without_menu(
    db_session: Session, tmp_path: Path, restaurant_id: int
) -> None:
    """Falha no primeiro envio não deixa pratos nem índice para trás."""
    broken = DishIndexStore(tmp_path, FailingEmbeddings())

    with pytest.raises(MenuProcessingError):
        make_service(broken, structurer_returning("Salmão")).ingest(db_session, restaurant_id, [b"novo"])

    assert menu_names(db_session, restaurant_id) == []
    assert broken.has_index(restaurant_id) is False


def test_unexpected_database_error_is_wrapped_and_rolled_back(
    db_session: Session, store: DishIndexStore, restaurant_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Erro inesperado ao gravar vira 500 com mensagem em português, sem expor a causa, e desfaz a troca."""
    make_service(store, structurer_returning("Risoto cogumelos")).ingest(db_session, restaurant_id, [b"antigo"])

    def explode(*args: object, **kwargs: object) -> None:
        """Simula uma falha do banco no meio da troca."""
        raise RuntimeError("detalhe técnico secreto")

    monkeypatch.setattr(DishRepository, "replace_for_restaurant", explode)

    with pytest.raises(MenuProcessingError) as error:
        make_service(store, structurer_returning("Salmão")).ingest(db_session, restaurant_id, [b"novo"])

    assert "secreto" not in error.value.message
    assert menu_names(db_session, restaurant_id) == ["Risoto cogumelos"]


def test_llm_failure_keeps_previous_menu(
    db_session: Session, store: DishIndexStore, restaurant_id: int
) -> None:
    """Groq indisponível durante a estruturação: 503 e o cardápio anterior continua valendo."""
    make_service(store, structurer_returning("Risoto cogumelos")).ingest(db_session, restaurant_id, [b"antigo"])

    def fail(messages: list) -> MenuExtraction:
        """Simula uma queda de conexão com a Groq."""
        raise APIConnectionError(request=httpx.Request("POST", "https://api.groq.com"))

    with pytest.raises(LLMUnavailableError):
        make_service(store, MenuStructurer(RunnableLambda(fail))).ingest(db_session, restaurant_id, [b"novo"])

    assert menu_names(db_session, restaurant_id) == ["Risoto cogumelos"]
    assert searched_names(db_session, store, restaurant_id, "risoto") == ["Risoto cogumelos"]


def test_publish_failure_after_commit_is_reported(
    db_session: Session, store: DishIndexStore, restaurant_id: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Se a troca do arquivo falhar depois do commit, o erro diz que a busca não foi atualizada.

    É o caso raro documentado: a listagem já mostra o cardápio novo e a busca
    segue com o antigo até o próximo envio.
    """
    make_service(store, structurer_returning("Risoto cogumelos")).ingest(db_session, restaurant_id, [b"antigo"])

    def fail_publish(restaurant_id: int) -> None:
        """Simula uma falha ao trocar o arquivo do índice."""
        raise OSError("permissão negada")

    monkeypatch.setattr(store, "publish", fail_publish)

    with pytest.raises(MenuProcessingError) as error:
        make_service(store, structurer_returning("Salmão")).ingest(db_session, restaurant_id, [b"novo"])

    assert "Envie o cardápio novamente" in error.value.message
    assert menu_names(db_session, restaurant_id) == ["Salmão"]


def test_menu_swap_holds_the_restaurant_lock(
    db_session: Session, store: DishIndexStore, restaurant_id: int
) -> None:
    """A troca do cardápio espera o lock do restaurante, para serializar envios simultâneos."""
    service = make_service(store, structurer_returning("Pudim"))
    finished = threading.Event()

    def run_ingest() -> None:
        """Processa o envio em outra thread e avisa quando termina."""
        service.ingest(db_session, restaurant_id, [b"pagina"])
        finished.set()

    with store.lock_for(restaurant_id):
        thread = threading.Thread(target=run_ingest)
        thread.start()
        assert finished.wait(timeout=0.3) is False

    assert finished.wait(timeout=5) is True
    thread.join()


def test_locks_are_per_restaurant(
    db_session: Session, store: DishIndexStore, restaurant_id: int
) -> None:
    """Segurar o lock de um restaurante não bloqueia o envio de outro."""
    other = RestaurantRepository.add(db_session, Restaurant(name="Bistrô"))
    db_session.commit()
    service = make_service(store, structurer_returning("Pudim"))

    with store.lock_for(restaurant_id):
        service.ingest(db_session, other.id, [b"pagina"])

    assert menu_names(db_session, other.id) == ["Pudim"]


@pytest.mark.parametrize(
    ("price", "expected"),
    [(52.0, Decimal("52.00")), (48.5, Decimal("48.50")), (0.0, Decimal("0.00")), (None, None), (1e12, None)],
)
def test_price_conversion(price: float | None, expected: Decimal | None) -> None:
    """O preço vira decimal com duas casas; valor que não cabe na coluna fica ausente."""
    assert to_dish(0, ExtractedDish(name="Pudim", price=price)).price == expected
