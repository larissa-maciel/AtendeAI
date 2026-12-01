from sqlalchemy.orm import Session

from repositories import DishRepository
from services.ingestion.rag.index_store import DishIndexStore


def reindex_all(db: Session, store: DishIndexStore) -> list[int]:
    """Reconstrói o índice de todos os restaurantes que têm cardápio, a partir do SQL.

    É o caminho para trocar o modelo de embedding: os vetores mudam de
    dimensão e de valor, mas os pratos continuam no banco, então não é preciso
    refazer o OCR. Devolve os ids dos restaurantes reindexados.
    """
    restaurant_ids = DishRepository.restaurant_ids_with_menu(db)
    for restaurant_id in restaurant_ids:
        store.rebuild(restaurant_id, DishRepository.list_all(db, restaurant_id))
    return restaurant_ids
