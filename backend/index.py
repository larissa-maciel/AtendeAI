import logging
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from sqlalchemy.exc import OperationalError

from core.error_handlers import register_error_handlers
from data.database import Base, engine
from routes import conversation_router, message_router, restaurant_router, user_router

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
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Prepara o banco antes de a API começar a receber requisições."""
    wait_for_db()
    yield


app = FastAPI(title="AtendeAI", lifespan=lifespan)
register_error_handlers(app)
app.include_router(restaurant_router)
app.include_router(user_router)
app.include_router(conversation_router)
app.include_router(message_router)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
