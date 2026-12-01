from typing import Annotated

from fastapi import Depends, Query, Request
from sqlalchemy.orm import Session

from core.exceptions import NotFoundError
from core.settings import settings
from data.database import get_db
from models import Restaurant, User
from repositories import RestaurantRepository, UserRepository
from schemas.pagination import PageParams
from services.ingestion.menu_ingestion import MenuIngestionService
from services.ingestion.ocr import TesseractMenuTextExtractor
from services.ingestion.rag import DishIndexStore
from services.ingestion.structuring import build_menu_structurer

DbSession = Annotated[Session, Depends(get_db)]
PageQuery = Annotated[PageParams, Query()]


def get_restaurant(restaurant_id: int, db: DbSession) -> Restaurant:
    """Resolve o restaurante da rota ou responde `404`."""
    restaurant = RestaurantRepository.get(db, restaurant_id)
    if restaurant is None:
        raise NotFoundError("Restaurante não encontrado.")
    return restaurant


RestaurantDep = Annotated[Restaurant, Depends(get_restaurant)]


def get_user(external_id: str, restaurant: RestaurantDep, db: DbSession) -> User:
    """Resolve o cliente da rota dentro do restaurante da rota, ou responde `404`.

    A mensagem é a mesma quando o cliente existe só em outro restaurante, para
    não revelar dados de um restaurante a partir da rota de outro.
    """
    user = UserRepository.get_by_external_id(db, restaurant.id, external_id)
    if user is None:
        raise NotFoundError("Usuário não encontrado.")
    return user


UserDep = Annotated[User, Depends(get_user)]


def get_index_store(request: Request) -> DishIndexStore:
    """Devolve o armazenamento de índices criado na subida da aplicação."""
    return request.app.state.index_store


IndexStoreDep = Annotated[DishIndexStore, Depends(get_index_store)]


def get_ingestion_service(index_store: IndexStoreDep) -> MenuIngestionService:
    """Monta o serviço de ingestão de cardápio com as dependências reais.

    Os testes substituem esta função por uma que devolve o serviço com OCR,
    LLM e embeddings falsos.
    """
    extractor = TesseractMenuTextExtractor(lang=settings.tesseract_lang, psm=settings.tesseract_psm)
    return MenuIngestionService(extractor, build_menu_structurer(), index_store)


IngestionServiceDep = Annotated[MenuIngestionService, Depends(get_ingestion_service)]
