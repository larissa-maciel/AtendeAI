import threading
from pathlib import Path

import faiss
import pytest

from core.exceptions import MenuProcessingError
from models import Dish
from services.ingestion.rag import DishIndexStore
from services.ingestion.rag import index_store as index_store_module
from tests.fakes import FailingEmbeddings, KeywordEmbeddings, OtherDimensionEmbeddings


def dish(dish_id: int, name: str, ingredients: list[str] | None = None) -> Dish:
    """Cria um prato já com id, como se tivesse sido gravado no SQL."""
    return Dish(id=dish_id, name=name, ingredients=ingredients or [], position=dish_id)


MENU = [
    dish(1, "Risoto de cogumelos", ["arroz", "cogumelos"]),
    dish(2, "Lasanha", ["massa", "carne", "queijo"]),
    dish(3, "Pudim", ["doce"]),
]


@pytest.fixture
def store(tmp_path: Path) -> DishIndexStore:
    """Armazenamento de índices numa pasta temporária, com embeddings falsos por palavra-chave."""
    return DishIndexStore(tmp_path / "indexes", KeywordEmbeddings())


def test_search_returns_closest_dish_first(store: DishIndexStore) -> None:
    """A busca devolve o prato mais próximo da consulta em primeiro lugar."""
    store.rebuild(1, MENU)

    hits = store.search(1, "risoto com cogumelos")

    assert hits[0].dish_id == 1
    assert hits[0].score > hits[1].score


def test_search_without_index_returns_empty_list(store: DishIndexStore) -> None:
    """Restaurante sem índice devolve lista vazia, sem erro."""
    assert store.search(1, "risoto") == []
    assert store.has_index(1) is False


def test_k_larger_than_menu_returns_every_dish(store: DishIndexStore) -> None:
    """Pedir mais resultados que pratos devolve todos os pratos, sem ids inválidos."""
    store.rebuild(1, MENU)

    hits = store.search(1, "doce", k=50)

    assert sorted(hit.dish_id for hit in hits) == [1, 2, 3]


def test_k_limits_number_of_results(store: DishIndexStore) -> None:
    """O parâmetro k limita a quantidade de resultados."""
    store.rebuild(1, MENU)

    assert len(store.search(1, "doce", k=2)) == 2


def test_restaurants_do_not_see_each_other(store: DishIndexStore) -> None:
    """Cada restaurante só encontra os próprios pratos, mesmo com a consulta idêntica."""
    store.rebuild(1, [dish(10, "Pudim", ["doce"])])
    store.rebuild(2, [dish(20, "Lasanha", ["massa", "queijo"])])

    assert [hit.dish_id for hit in store.search(1, "pudim doce")] == [10]
    assert [hit.dish_id for hit in store.search(2, "pudim doce")] == [20]


def test_publish_replaces_previous_index(store: DishIndexStore) -> None:
    """Publicar um índice novo troca o anterior: pratos antigos deixam de ser encontrados."""
    store.rebuild(1, MENU)

    store.rebuild(1, [dish(7, "Salmão", ["salmão"])])

    assert [hit.dish_id for hit in store.search(1, "risoto cogumelos", k=10)] == [7]


def test_staged_index_is_invisible_until_published(store: DishIndexStore) -> None:
    """Enquanto não for publicado, o índice em preparação não afeta as buscas."""
    store.rebuild(1, MENU)

    store.stage(1, [dish(7, "Salmão", ["salmão"])])

    assert {hit.dish_id for hit in store.search(1, "salmão", k=10)} == {1, 2, 3}
    store.publish(1)
    assert [hit.dish_id for hit in store.search(1, "salmão", k=10)] == [7]


def test_failure_while_building_keeps_previous_index(tmp_path: Path) -> None:
    """Se a geração dos embeddings falha, o índice anterior continua valendo e nada fica pela metade."""
    working = DishIndexStore(tmp_path, KeywordEmbeddings())
    working.rebuild(1, MENU)
    broken = DishIndexStore(tmp_path, FailingEmbeddings())

    with pytest.raises(RuntimeError):
        broken.stage(1, [dish(7, "Salmão")])

    assert broken.staging_path(1).exists() is False
    assert [hit.dish_id for hit in working.search(1, "risoto cogumelos")][0] == 1


def test_failure_after_partial_write_removes_temporary_file(
    store: DishIndexStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Se a gravação falha com o arquivo já criado (disco cheio, por exemplo), ele é apagado e o índice anterior segue valendo."""
    store.rebuild(1, MENU)

    def write_then_fail(self: Path, data: bytes) -> int:
        """Cria o arquivo com parte do conteúdo e levanta erro, como um disco cheio."""
        self.write_bytes_original(data[:10])
        raise OSError("disco cheio")

    monkeypatch.setattr(Path, "write_bytes_original", Path.write_bytes, raising=False)
    monkeypatch.setattr(Path, "write_bytes", write_then_fail)

    with pytest.raises(OSError):
        store.stage(1, [dish(7, "Salmão", ["salmão"])])
    monkeypatch.undo()

    assert store.staging_path(1).exists() is False
    assert store.search(1, "risoto cogumelos")[0].dish_id == 1


def test_scores_are_cosine_similarity(store: DishIndexStore) -> None:
    """A pontuação é similaridade de cosseno: 1.0 para o texto idêntico e nunca acima de 1."""
    store.rebuild(1, [dish(1, "Pudim doce", ["doce"]), dish(2, "Lasanha", ["massa"])])

    exact = store.search(1, "Pudim doce doce")[0]
    repeated = store.search(1, "doce doce doce doce doce doce")

    assert exact.dish_id == 1
    assert exact.score == pytest.approx(1.0, abs=0.01)
    assert all(-1.0 <= hit.score <= 1.0 + 1e-5 for hit in repeated)


def test_first_build_failure_leaves_no_index(tmp_path: Path) -> None:
    """Falha na primeira indexação não deixa índice nem arquivo temporário para trás."""
    broken = DishIndexStore(tmp_path, FailingEmbeddings())

    with pytest.raises(RuntimeError):
        broken.rebuild(1, MENU)

    assert broken.has_index(1) is False
    assert broken.staging_path(1).exists() is False


def test_discard_removes_staged_index_only(store: DishIndexStore) -> None:
    """Descartar apaga só o índice em preparação e mantém o publicado."""
    store.rebuild(1, MENU)
    store.stage(1, [dish(7, "Salmão")])

    store.discard(1)

    assert store.staging_path(1).exists() is False
    assert store.has_index(1) is True


def test_stage_rejects_empty_menu(store: DishIndexStore) -> None:
    """Não é possível indexar um cardápio sem pratos."""
    with pytest.raises(ValueError):
        store.stage(1, [])


def test_file_replaced_by_another_instance_forces_reload(tmp_path: Path) -> None:
    """Outra instância (por exemplo, outro processo) troca o arquivo e esta recarrega na próxima busca."""
    reader = DishIndexStore(tmp_path, KeywordEmbeddings())
    writer = DishIndexStore(tmp_path, KeywordEmbeddings())
    writer.rebuild(1, MENU)
    assert [hit.dish_id for hit in reader.search(1, "risoto cogumelos")][0] == 1

    writer.rebuild(1, [dish(7, "Salmão", ["salmão"])])

    assert [hit.dish_id for hit in reader.search(1, "salmão", k=10)] == [7]


def test_unchanged_file_is_not_reloaded(store: DishIndexStore, monkeypatch: pytest.MonkeyPatch) -> None:
    """Com o arquivo igual, as buscas seguintes usam o índice em memória."""
    store.rebuild(1, MENU)
    calls: list[int] = []
    original = faiss.deserialize_index

    def counting(data):
        """Conta quantas vezes o índice é lido do arquivo."""
        calls.append(1)
        return original(data)

    monkeypatch.setattr(index_store_module.faiss, "deserialize_index", counting)

    store.search(1, "doce")
    store.search(1, "doce")
    store.search(1, "massa")

    assert len(calls) == 1


def test_index_removed_from_disk_is_forgotten(store: DishIndexStore) -> None:
    """Se o arquivo some, a busca deixa de usar o índice que estava em memória."""
    store.rebuild(1, MENU)
    store.search(1, "doce")

    store.index_path(1).unlink()

    assert store.search(1, "doce") == []


def test_index_from_another_model_raises_clear_error(tmp_path: Path) -> None:
    """Índice gerado por um modelo de outra dimensão pede reconstrução, em vez de quebrar o FAISS."""
    DishIndexStore(tmp_path, OtherDimensionEmbeddings()).rebuild(1, MENU)
    current = DishIndexStore(tmp_path, KeywordEmbeddings())

    with pytest.raises(MenuProcessingError) as error:
        current.search(1, "doce")

    assert "reconstruído" in error.value.message


def test_lock_is_shared_per_restaurant(store: DishIndexStore) -> None:
    """O mesmo restaurante sempre recebe o mesmo lock, e restaurantes diferentes recebem locks distintos."""
    assert store.lock_for(1) is store.lock_for(1)
    assert store.lock_for(1) is not store.lock_for(2)


def test_lock_serializes_concurrent_rebuilds(store: DishIndexStore) -> None:
    """Dois envios simultâneos do mesmo restaurante não ficam dentro da seção crítica ao mesmo tempo."""
    inside = 0
    max_inside = 0
    guard = threading.Lock()

    def critical_section() -> None:
        """Entra na seção crítica protegida pelo lock do restaurante e mede a concorrência."""
        nonlocal inside, max_inside
        with store.lock_for(1):
            with guard:
                inside += 1
                max_inside = max(max_inside, inside)
            store.stage(1, MENU)
            store.publish(1)
            with guard:
                inside -= 1

    threads = [threading.Thread(target=critical_section) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert max_inside == 1
    assert store.has_index(1) is True


def test_index_path_with_non_ascii_directory(tmp_path: Path) -> None:
    """Pasta de índices com acento funciona, porque o FAISS não recebe o caminho."""
    store = DishIndexStore(tmp_path / "índices cardápio", KeywordEmbeddings())

    store.rebuild(1, MENU)

    assert store.search(1, "risoto cogumelos")[0].dish_id == 1
