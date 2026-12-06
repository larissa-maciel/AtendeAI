import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.api.widget_helpers import SITE, create_restaurant


@pytest.fixture
def widget_client(app: FastAPI) -> TestClient:
    """Navegador na página do restaurante: manda o `Origin` permitido e nenhuma chave de administração."""
    return TestClient(app, headers={"Origin": SITE})


@pytest.fixture
def cantina(client: TestClient) -> dict:
    """A Cantina da Nonna, que aceita o widget em `http://localhost:8030`, com as credenciais do cadastro."""
    return create_restaurant(client)
