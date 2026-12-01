import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from routes.dependencies import PageQuery
from schemas.pagination import Page, PageParams


@pytest.fixture
def pagination_client() -> TestClient:
    """Aplicação mínima que só devolve os parâmetros de paginação recebidos."""
    app = FastAPI()

    @app.get("/items")
    def list_items(params: PageQuery) -> dict[str, int]:
        """Ecoa os parâmetros validados pela dependência de paginação."""
        return {"page": params.page, "page_size": params.page_size, "offset": params.offset}

    return TestClient(app)


def test_page_params_defaults() -> None:
    """Sem parâmetros, a listagem começa na página 1 com 20 itens."""
    params = PageParams()

    assert params.page == 1
    assert params.page_size == 20
    assert params.offset == 0


def test_page_params_offset() -> None:
    """O deslocamento pula as páginas anteriores inteiras."""
    assert PageParams(page=3, page_size=10).offset == 20


@pytest.mark.parametrize("values", [{"page": 0}, {"page_size": 0}, {"page_size": 101}])
def test_page_params_rejects_out_of_range(values: dict[str, int]) -> None:
    """Página menor que 1 e tamanho fora de 1..100 são rejeitados."""
    with pytest.raises(ValidationError):
        PageParams(**values)


def test_page_build_keeps_request_params() -> None:
    """A página devolve os itens, o total e os parâmetros pedidos."""
    page = Page[int].build(items=[1, 2], total=45, params=PageParams(page=2, page_size=2))

    assert page.model_dump() == {"items": [1, 2], "total": 45, "page": 2, "page_size": 2}


def test_dependency_applies_defaults(pagination_client: TestClient) -> None:
    """A dependência aplica os valores padrão quando a query string não os traz."""
    response = pagination_client.get("/items")

    assert response.status_code == 200
    assert response.json() == {"page": 1, "page_size": 20, "offset": 0}


@pytest.mark.parametrize("query", ["page=0", "page_size=101", "page_size=0"])
def test_dependency_rejects_out_of_range(pagination_client: TestClient, query: str) -> None:
    """A dependência responde 422 para página ou tamanho fora dos limites."""
    response = pagination_client.get(f"/items?{query}")

    assert response.status_code == 422
