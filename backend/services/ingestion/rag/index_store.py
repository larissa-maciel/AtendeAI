import os
import threading
from dataclasses import dataclass
from pathlib import Path

import faiss
import numpy as np
from langchain_core.embeddings import Embeddings

from core.exceptions import MenuProcessingError
from models import Dish
from services.ingestion.rag.dish_text import dish_to_text

INDEX_FILE_NAME = "index.faiss"
STAGING_SUFFIX = ".tmp"

FileSignature = tuple[int, int, int]


@dataclass(frozen=True)
class IndexHit:
    """Prato encontrado na busca e o quão próximo ele ficou da consulta (1.0 é idêntico)."""

    dish_id: int
    score: float


class DishIndexStore:
    """Guarda um índice FAISS por restaurante, com o `dish_id` como identificador de cada vetor.

    O índice só responde "quais pratos estão mais perto desta consulta": os
    dados do prato vêm sempre do SQL. Cada restaurante tem o próprio arquivo
    (`<indexes_dir>/<restaurant_id>/index.faiss`), então uma busca nunca
    enxerga pratos de outro restaurante, por construção.

    A escrita é em duas etapas, `stage` e `publish`, para que o envio do
    cardápio só troque o índice depois de o SQL ter sido confirmado. A troca é
    um `os.replace` do arquivo, que é atômico: quem busca vê o índice antigo ou
    o novo, nunca um estado intermediário. O índice é lido e gravado como bytes
    pelo Python, e não por caminho pelo FAISS, para não depender de como a
    biblioteca em C trata caminhos com acento.
    """

    def __init__(self, indexes_dir: Path, embeddings: Embeddings) -> None:
        """Guarda a pasta dos índices e o modelo de embedding, ambos injetados."""
        self.indexes_dir = indexes_dir
        self.embeddings = embeddings
        self.cache: dict[int, tuple[FileSignature, faiss.Index]] = {}
        self.cache_lock = threading.Lock()
        self.restaurant_locks: dict[int, threading.Lock] = {}
        self.restaurant_locks_guard = threading.Lock()

    def index_path(self, restaurant_id: int) -> Path:
        """Caminho do índice publicado do restaurante."""
        return self.indexes_dir / str(restaurant_id) / INDEX_FILE_NAME

    def staging_path(self, restaurant_id: int) -> Path:
        """Caminho do índice em preparação, ainda não visível para as buscas."""
        return self.index_path(restaurant_id).with_name(INDEX_FILE_NAME + STAGING_SUFFIX)

    def lock_for(self, restaurant_id: int) -> threading.Lock:
        """Devolve o lock do restaurante, para serializar envios de cardápio simultâneos.

        O lock não é reentrante: quem o segura chama `stage` e `publish`, mas
        não `rebuild`, que adquire o lock por conta própria.
        """
        with self.restaurant_locks_guard:
            return self.restaurant_locks.setdefault(restaurant_id, threading.Lock())

    def has_index(self, restaurant_id: int) -> bool:
        """Indica se o restaurante tem um índice publicado."""
        return self.index_path(restaurant_id).is_file()

    def stage(self, restaurant_id: int, dishes: list[Dish]) -> None:
        """Gera o índice dos pratos e o grava em preparação, sem afetar o publicado.

        Se algo falhar, o arquivo em preparação é apagado e o erro sobe, de modo
        que o índice anterior continua valendo.
        """
        if not dishes:
            raise ValueError("Não é possível indexar um cardápio sem pratos.")
        staging = self.staging_path(restaurant_id)
        try:
            vectors = self.embed_documents([dish_to_text(dish) for dish in dishes])
            index = faiss.IndexIDMap2(faiss.IndexFlatIP(vectors.shape[1]))
            index.add_with_ids(vectors, np.array([dish.id for dish in dishes], dtype=np.int64))
            staging.parent.mkdir(parents=True, exist_ok=True)
            staging.write_bytes(faiss.serialize_index(index).tobytes())
        except BaseException:
            staging.unlink(missing_ok=True)
            raise

    def publish(self, restaurant_id: int) -> None:
        """Troca o índice publicado pelo que estava em preparação, de forma atômica."""
        os.replace(self.staging_path(restaurant_id), self.index_path(restaurant_id))

    def discard(self, restaurant_id: int) -> None:
        """Apaga o índice em preparação, se existir, sem tocar no publicado."""
        self.staging_path(restaurant_id).unlink(missing_ok=True)

    def rebuild(self, restaurant_id: int, dishes: list[Dish]) -> None:
        """Reconstrói e publica o índice do restaurante a partir dos pratos informados."""
        with self.lock_for(restaurant_id):
            self.stage(restaurant_id, dishes)
            self.publish(restaurant_id)

    def search(self, restaurant_id: int, query: str, k: int = 6) -> list[IndexHit]:
        """Devolve até `k` pratos do restaurante mais próximos da consulta, do melhor para o pior.

        Restaurante sem índice devolve lista vazia. Levanta `MenuProcessingError`
        se o índice foi gerado por um modelo de embedding diferente do atual, o
        que exige reconstruí-lo.
        """
        index = self.load(restaurant_id)
        if index is None:
            return []
        vector = self.embed_documents([query], as_query=True)
        if vector.shape[1] != index.d:
            raise MenuProcessingError(
                "O índice do cardápio foi gerado com outro modelo e precisa ser reconstruído."
            )
        scores, ids = index.search(vector, min(k, index.ntotal))
        return [
            IndexHit(dish_id=int(dish_id), score=float(score))
            for dish_id, score in zip(ids[0], scores[0], strict=True)
            if dish_id >= 0
        ]

    def embed_documents(self, texts: list[str], as_query: bool = False) -> np.ndarray:
        """Gera os vetores dos textos, em float32 e com norma 1, como o FAISS espera.

        Com vetores de norma 1, o produto interno é a similaridade de cosseno.
        A normalização é refeita aqui para valer com qualquer modelo injetado.
        """
        raw = (
            [self.embeddings.embed_query(texts[0])]
            if as_query
            else self.embeddings.embed_documents(texts)
        )
        vectors = np.ascontiguousarray(raw, dtype=np.float32)
        faiss.normalize_L2(vectors)
        return vectors

    def load(self, restaurant_id: int) -> faiss.Index | None:
        """Devolve o índice do restaurante, relendo o arquivo só quando ele mudou.

        A assinatura do arquivo (data, inode e tamanho) é comparada a cada
        busca. Como a publicação troca o arquivo por outro, a assinatura muda e
        a próxima busca recarrega, inclusive em outro processo do servidor.
        """
        path = self.index_path(restaurant_id)
        try:
            stat = path.stat()
        except FileNotFoundError:
            with self.cache_lock:
                self.cache.pop(restaurant_id, None)
            return None
        signature = (stat.st_mtime_ns, stat.st_ino, stat.st_size)
        with self.cache_lock:
            cached = self.cache.get(restaurant_id)
            if cached is not None and cached[0] == signature:
                return cached[1]
            try:
                data = np.frombuffer(path.read_bytes(), dtype=np.uint8)
            except FileNotFoundError:
                self.cache.pop(restaurant_id, None)
                return None
            index = faiss.deserialize_index(data)
            self.cache[restaurant_id] = (signature, index)
            return index
