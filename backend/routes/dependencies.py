from typing import Annotated

from fastapi import Depends, Query, Request
from langchain_core.runnables import Runnable
from sqlalchemy.orm import Session

from core.exceptions import NotFoundError
from core.settings import settings
from data.database import get_db
from models import Restaurant
from repositories import RestaurantRepository
from schemas.pagination import PageParams
from services.graph.graph import build_default_graph
from services.graph.state import GraphState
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


def get_assistant_graph(index_store: IndexStoreDep, db: DbSession) -> Runnable[GraphState, GraphState]:
    """Monta o grafo do assistente com os modelos da Groq e o cardápio do restaurante.

    Montar o grafo não chama a Groq. Os testes substituem esta função por uma
    que devolve um grafo falso.
    """
    return build_default_graph(index_store, db)


AssistantGraphDep = Annotated[Runnable[GraphState, GraphState], Depends(get_assistant_graph)]
