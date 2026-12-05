import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from sqlalchemy.exc import OperationalError

from core.cors import PrefixCORSMiddleware
from core.error_handlers import register_error_handlers
from core.logging import configure_logging
from core.openapi import install_openapi_file_format
from core.request_limits import limit_menu_upload_size
from core.settings import settings
from data.database import Base, engine
from routes import (
    health_router,
    menu_router,
    message_router,
    restaurant_router,
    user_router,
    widget_message_router,
    widget_session_router,
)
from services.graph.utils.run_trail import attach_run_trail_handler
from services.ingestion.rag import DishIndexStore, build_embeddings

configure_logging(settings.log_level)
attach_run_trail_handler()
logger = logging.getLogger(__name__)


def wait_for_db(max_retries: int = 10, delay: int = 3) -> None:
    """Cria as tabelas que faltam, tentando de novo enquanto o banco não responde."""
    if max_retries < 1:
        raise ValueError("max_retries must be at least 1.")
    if delay < 0:
        raise ValueError("delay cannot be negative.")

    for attempt in range(1, max_retries + 1):
        try:
            Base.metadata.create_all(bind=engine)
        except OperationalError as error:
            logger.warning(
                "Database is not ready (attempt %s/%s).",
                attempt,
                max_retries,
            )
            if attempt == max_retries:
                raise RuntimeError("Could not connect to the database.") from error
            time.sleep(delay)
        else:
            logger.info("Database tables created or verified.")
            return


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Prepara o banco e carrega o modelo de embedding antes de a API receber requisições.

    O modelo é carregado uma única vez e guardado em `app.state`: assim a
    primeira mensagem de um cliente não paga o carregamento, que leva dezenas
    de segundos e baixa o modelo na primeira execução.
    """
    wait_for_db()
    embeddings = build_embeddings()
    app.state.embeddings = embeddings
    app.state.index_store = DishIndexStore(settings.indexes_dir, embeddings)
    yield


app = FastAPI(title="AtendeAI", lifespan=lifespan)
register_error_handlers(app)
install_openapi_file_format(app)
app.middleware("http")(limit_menu_upload_size)
app.add_middleware(
    PrefixCORSMiddleware,
    prefix="/widget",
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(health_router)
app.include_router(restaurant_router)
app.include_router(user_router)
app.include_router(menu_router)
app.include_router(message_router)
app.include_router(widget_session_router)
app.include_router(widget_message_router)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
