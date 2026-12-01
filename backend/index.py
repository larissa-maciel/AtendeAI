import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.exc import OperationalError

from data.database import Base, engine
from routes import conversation_router, message_router, user_router
import uvicorn

logger = logging.getLogger(__name__)


def wait_for_db(max_retries: int = 10, delay: int = 3) -> None:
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
async def lifespan(_: FastAPI):
    wait_for_db()
    yield


app = FastAPI(title="AtendeAI", lifespan=lifespan)
app.include_router(user_router)
app.include_router(conversation_router)
app.include_router(message_router)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
