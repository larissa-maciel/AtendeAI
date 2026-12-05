import logging
import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool


TEST_ADMIN_API_KEY = "chave-de-administracao-dos-testes-0123456789"
TEST_WIDGET_SESSION_SECRET = "segredo-das-sessoes-do-widget-dos-testes-0123456789"


def pytest_configure(config: pytest.Config) -> None:
    """Garante chaves e segredos fictícios para que as configurações carreguem sem `.env`.

    Os testes nunca chamam a Groq de verdade: LLM, embeddings e OCR são
    substituídos por versões falsas. A chave de administração e o segredo das
    sessões são fixos, para os testes poderem usá-los nas requisições.
    """
    if not (os.environ.get("GROQ_API_KEY") or os.environ.get("GROK_API_KEY")):
        os.environ["GROQ_API_KEY"] = "test-key"
    os.environ["ADMIN_API_KEY"] = TEST_ADMIN_API_KEY
    os.environ["WIDGET_SESSION_SECRET"] = TEST_WIDGET_SESSION_SECRET


@pytest.fixture
def engine() -> Iterator[Engine]:
    """Cria um banco SQLite em memória, isolado por teste, com todas as tabelas."""
    from data.database import Base
    import models

    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=test_engine)
    yield test_engine
    test_engine.dispose()


@pytest.fixture
def session_factory(engine: Engine) -> sessionmaker[Session]:
    """Fábrica de sessões ligada ao banco do teste."""
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture
def db_session(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    """Sessão para testes de repositório e de serviço."""
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def app(session_factory: sessionmaker[Session]):
    """Aplicação FastAPI com `get_db` apontando para o banco do teste.

    O `lifespan` não roda, porque o `TestClient` não é usado como gerenciador
    de contexto: os testes não tocam o banco local nem carregam o modelo de
    embedding.
    """
    from data.database import get_db
    from index import app as fastapi_app

    def override_get_db() -> Iterator[Session]:
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    fastapi_app.dependency_overrides[get_db] = override_get_db
    yield fastapi_app
    fastapi_app.dependency_overrides.clear()


@pytest.fixture
def client(app) -> TestClient:
    """Cliente HTTP de teste da aplicação, com a chave de administração em toda requisição."""
    return TestClient(app, headers={"X-API-Key": TEST_ADMIN_API_KEY})


@pytest.fixture
def anonymous_client(app) -> TestClient:
    """Cliente HTTP de teste sem nenhum header, para as rotas abertas e as recusas por falta de chave."""
    return TestClient(app)


class RecordCollector(logging.Handler):
    """Handler de teste que guarda os registros recebidos, sem formatá-los."""

    def __init__(self) -> None:
        """Começa com a lista de registros vazia."""
        super().__init__()
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        """Guarda o registro."""
        self.records.append(record)


@pytest.fixture
def graph_records() -> Iterator[list[logging.LogRecord]]:
    """Captura os registros do logger do grafo no nível `INFO`.

    O `caplog` fica no logger raiz, e o logger do grafo não propaga para ele
    quando a aplicação liga a trilha: por isso o coletor é ligado direto nele.
    """
    from services.graph.utils.run_log import GRAPH_LOGGER_NAME

    logger = logging.getLogger(GRAPH_LOGGER_NAME)
    collector = RecordCollector()
    previous_level = logger.level
    logger.addHandler(collector)
    logger.setLevel(logging.INFO)
    yield collector.records
    logger.removeHandler(collector)
    logger.setLevel(previous_level)
