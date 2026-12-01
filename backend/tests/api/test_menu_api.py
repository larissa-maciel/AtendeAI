import io
from dataclasses import dataclass, field
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from groq import APIConnectionError
from langchain_core.runnables import RunnableLambda
from PIL import Image

from core.settings import settings
from routes.dependencies import get_ingestion_service
from services.ingestion.menu_ingestion import MenuIngestionService
from services.ingestion.rag import DishIndexStore
from services.ingestion.structuring import ExtractedDish, MenuExtraction, MenuStructurer
from tests.fakes import FailingEmbeddings, KeywordEmbeddings


def image_bytes(image_format: str) -> bytes:
    """Gera uma imagem pequena e válida no formato pedido (PNG, JPEG ou WEBP)."""
    buffer = io.BytesIO()
    Image.new("RGB", (40, 40), "white").save(buffer, format=image_format)
    return buffer.getvalue()


PNG = image_bytes("PNG")
JPEG = image_bytes("JPEG")
WEBP = image_bytes("WEBP")
PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n"


@dataclass
class Script:
    """Roteiro dos dublês de OCR e LLM de um teste, e o registro do que foi chamado."""

    pages: list[str] = field(default_factory=lambda: ["texto da pagina"])
    dishes: list[ExtractedDish] = field(default_factory=list)
    extract_calls: int = 0
    structure_calls: int = 0
    llm_error: Exception | None = None


class ScriptedExtractor:
    """OCR falso que devolve, a cada imagem, o texto da página correspondente do roteiro."""

    def __init__(self, script: Script) -> None:
        """Guarda o roteiro do teste."""
        self.script = script

    def extract(self, image_bytes: bytes) -> str:
        """Devolve o texto da próxima página e conta a chamada."""
        index = self.script.extract_calls
        self.script.extract_calls += 1
        return self.script.pages[min(index, len(self.script.pages) - 1)]


@dataclass
class Setup:
    """Tudo que um teste de API precisa: o roteiro, o armazenamento de índices e o cliente."""

    script: Script
    store: DishIndexStore
    client: TestClient


@pytest.fixture
def setup(app: FastAPI, client: TestClient, tmp_path: Path) -> Setup:
    """Liga a API a um serviço de ingestão com OCR, LLM e embeddings falsos."""
    script = Script()
    store = DishIndexStore(tmp_path, KeywordEmbeddings())

    def respond(messages: list) -> MenuExtraction:
        """Devolve os pratos do roteiro, ou falha se o roteiro pedir erro da Groq."""
        script.structure_calls += 1
        if script.llm_error is not None:
            raise script.llm_error
        return MenuExtraction(dishes=script.dishes)

    service = MenuIngestionService(ScriptedExtractor(script), MenuStructurer(RunnableLambda(respond)), store)
    app.dependency_overrides[get_ingestion_service] = lambda: service
    return Setup(script=script, store=store, client=client)


def dish(name: str, **fields: object) -> ExtractedDish:
    """Cria um prato extraído com o nome dado."""
    return ExtractedDish(name=name, **fields)


def new_restaurant(client: TestClient) -> int:
    """Cadastra um restaurante pela API e devolve o id."""
    return client.post("/restaurants", json={"name": "Cantina"}).json()["id"]


def post_menu(client: TestClient, restaurant_id: int, *files: tuple[str, bytes, str]) -> httpx.Response:
    """Envia as imagens ao endpoint de cardápio, como um formulário multipart."""
    payload = [("images", file) for file in files]
    return client.post(f"/restaurants/{restaurant_id}/menu", files=payload)


def listed_names(client: TestClient, restaurant_id: int) -> list[str]:
    """Nomes dos pratos que a listagem devolve, na primeira página grande."""
    response = client.get(f"/restaurants/{restaurant_id}/menu/dishes?page_size=100")
    return [item["name"] for item in response.json()["items"]]


def test_upload_returns_extracted_dishes_in_order(setup: Setup) -> None:
    """Cenário "Cardápio de várias páginas": 201 com os pratos extraídos, na ordem."""
    rid = new_restaurant(setup.client)
    setup.script.pages = ["pagina 1", "pagina 2", "pagina 3"]
    setup.script.dishes = [dish("Bruschetta"), dish("Risoto cogumelos"), dish("Pudim doce")]

    response = post_menu(
        setup.client, rid, ("a.png", PNG, "image/png"), ("b.jpg", JPEG, "image/jpeg"), ("c.webp", WEBP, "image/webp")
    )

    assert response.status_code == 201
    assert [item["name"] for item in response.json()] == ["Bruschetta", "Risoto cogumelos", "Pudim doce"]
    assert [item["position"] for item in response.json()] == [0, 1, 2]
    assert setup.script.extract_calls == 3


def test_upload_response_fields(setup: Setup) -> None:
    """O prato devolvido traz id, descrição, ingredientes, preço numérico e categoria."""
    rid = new_restaurant(setup.client)
    setup.script.dishes = [
        dish("Risoto", description="Cremoso", ingredients=["arroz", "shiitake"], price=52.0, category="Principais"),
        dish("Pudim"),
    ]

    body = post_menu(setup.client, rid, ("a.png", PNG, "image/png")).json()

    assert body[0]["price"] == 52.0
    assert isinstance(body[0]["price"], float)
    assert body[0]["ingredients"] == ["arroz", "shiitake"]
    assert body[0]["category"] == "Principais"
    assert body[1]["price"] is None
    assert body[1]["ingredients"] == []
    assert body[1]["description"] is None


def test_upload_to_missing_restaurant(setup: Setup) -> None:
    """Cenário "Restaurante inexistente": 404 e nada é processado."""
    response = post_menu(setup.client, 999, ("a.png", PNG, "image/png"))

    assert response.status_code == 404
    assert setup.script.extract_calls == 0


def test_upload_without_files(setup: Setup) -> None:
    """Cenário "Nenhum arquivo": 422."""
    rid = new_restaurant(setup.client)

    response = setup.client.post(f"/restaurants/{rid}/menu")

    assert response.status_code == 422
    assert setup.script.extract_calls == 0


def test_upload_with_too_many_files(setup: Setup) -> None:
    """Cenário "Arquivos demais": 11 imagens dão 422, antes de qualquer processamento."""
    rid = new_restaurant(setup.client)
    files = [(f"{i}.png", PNG, "image/png") for i in range(11)]

    response = post_menu(setup.client, rid, *files)

    assert response.status_code == 422
    assert "no máximo 10" in response.json()["detail"]
    assert setup.script.extract_calls == 0


def test_upload_with_ten_files_is_accepted(setup: Setup) -> None:
    """O limite é inclusivo: exatamente 10 imagens são aceitas."""
    rid = new_restaurant(setup.client)
    setup.script.dishes = [dish("Pudim")]
    files = [(f"{i}.png", PNG, "image/png") for i in range(10)]

    assert post_menu(setup.client, rid, *files).status_code == 201


def test_pdf_is_rejected_with_415(setup: Setup) -> None:
    """Cenário "Tipo não suportado": PDF dá 415, antes de qualquer processamento."""
    rid = new_restaurant(setup.client)

    response = post_menu(setup.client, rid, ("menu.pdf", PDF, "application/pdf"))

    assert response.status_code == 415
    assert "JPEG, PNG ou WEBP" in response.json()["detail"]
    assert setup.script.extract_calls == 0


def test_type_is_decided_by_content_not_by_declared_header(setup: Setup) -> None:
    """Um PDF que se declara `image/png` é recusado, e um PNG declarado `text/plain` é aceito."""
    rid = new_restaurant(setup.client)
    setup.script.dishes = [dish("Pudim")]

    disguised = post_menu(setup.client, rid, ("falso.png", PDF, "image/png"))
    honest = post_menu(setup.client, rid, ("real.bin", PNG, "text/plain"))

    assert disguised.status_code == 415
    assert honest.status_code == 201


def test_one_invalid_file_rejects_the_whole_upload(setup: Setup) -> None:
    """Se um dos arquivos é inválido, nenhuma imagem do envio é processada."""
    rid = new_restaurant(setup.client)
    setup.script.dishes = [dish("Pudim")]

    response = post_menu(setup.client, rid, ("a.png", PNG, "image/png"), ("b.pdf", PDF, "application/pdf"))

    assert response.status_code == 415
    assert setup.script.extract_calls == 0
    assert listed_names(setup.client, rid) == []


def test_file_over_the_size_limit(setup: Setup, monkeypatch: pytest.MonkeyPatch) -> None:
    """Cenário "Arquivo grande demais": imagem acima do limite por arquivo dá 413."""
    monkeypatch.setattr(settings, "menu_max_file_mb", 1)
    rid = new_restaurant(setup.client)
    too_big = b"\x89PNG\r\n\x1a\n" + b"0" * (1024 * 1024 + 10)

    response = post_menu(setup.client, rid, ("grande.png", too_big, "image/png"))

    assert response.status_code == 413
    assert "no máximo 1 MB" in response.json()["detail"]
    assert setup.script.extract_calls == 0


def test_file_exactly_at_the_size_limit_is_accepted(setup: Setup, monkeypatch: pytest.MonkeyPatch) -> None:
    """O limite de tamanho é inclusivo: um arquivo com exatamente o máximo passa."""
    monkeypatch.setattr(settings, "menu_max_file_mb", 1)
    rid = new_restaurant(setup.client)
    setup.script.dishes = [dish("Pudim")]
    at_limit = PNG + b"0" * (1024 * 1024 - len(PNG))

    assert post_menu(setup.client, rid, ("limite.png", at_limit, "image/png")).status_code == 201


def test_oversized_body_is_rejected_before_reaching_the_route(
    setup: Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Corpo declarado maior que o máximo possível é barrado na entrada, com outra mensagem."""
    monkeypatch.setattr(settings, "menu_max_files", 1)
    monkeypatch.setattr(settings, "menu_max_file_mb", 1)
    rid = new_restaurant(setup.client)
    huge = PNG + b"0" * (3 * 1024 * 1024)

    response = post_menu(setup.client, rid, ("enorme.png", huge, "image/png"))

    assert response.status_code == 413
    assert "grande demais para um cardápio" in response.json()["detail"]
    assert setup.script.extract_calls == 0


def test_resending_replaces_previous_menu(setup: Setup) -> None:
    """Cenário "Cardápio trocado": o novo envio substitui o anterior na listagem e na busca."""
    rid = new_restaurant(setup.client)
    setup.script.dishes = [dish("Risoto cogumelos"), dish("Pudim doce")]
    post_menu(setup.client, rid, ("a.png", PNG, "image/png"))

    setup.script.dishes = [dish("Salmão")]
    post_menu(setup.client, rid, ("b.png", PNG, "image/png"))

    assert listed_names(setup.client, rid) == ["Salmão"]
    assert len(setup.store.search(rid, "risoto cogumelos", k=10)) == 1


def test_resending_same_images_gives_same_menu(setup: Setup) -> None:
    """Cenário "Reenvio": enviar as mesmas imagens duas vezes não duplica pratos."""
    rid = new_restaurant(setup.client)
    setup.script.dishes = [dish("Risoto cogumelos"), dish("Pudim doce")]

    post_menu(setup.client, rid, ("a.png", PNG, "image/png"))
    post_menu(setup.client, rid, ("a.png", PNG, "image/png"))

    assert listed_names(setup.client, rid) == ["Risoto cogumelos", "Pudim doce"]


def test_dishes_are_searchable_right_after_upload(setup: Setup) -> None:
    """Cenário "Busca logo após o envio": o prato enviado já é encontrado pela busca, sem reiniciar nada."""
    rid = new_restaurant(setup.client)
    setup.script.dishes = [dish("Risoto de cogumelos", ingredients=["cogumelos"]), dish("Pudim doce")]

    body = post_menu(setup.client, rid, ("a.png", PNG, "image/png")).json()

    hits = setup.store.search(rid, "risoto")
    assert hits[0].dish_id == body[0]["id"]


def test_unreadable_images_keep_previous_menu(setup: Setup) -> None:
    """Cenário "Imagem ilegível": 422 em português e o cardápio anterior continua valendo."""
    rid = new_restaurant(setup.client)
    setup.script.dishes = [dish("Risoto cogumelos")]
    post_menu(setup.client, rid, ("a.png", PNG, "image/png"))
    setup.script.pages = [""]

    response = post_menu(setup.client, rid, ("b.png", PNG, "image/png"))

    assert response.status_code == 422
    assert "ler nenhum texto" in response.json()["detail"]
    assert listed_names(setup.client, rid) == ["Risoto cogumelos"]


def test_no_dish_identified_keeps_previous_menu(setup: Setup) -> None:
    """Cenário "Nenhum prato identificado": 422 e o cardápio anterior continua valendo."""
    rid = new_restaurant(setup.client)
    setup.script.dishes = [dish("Risoto cogumelos")]
    post_menu(setup.client, rid, ("a.png", PNG, "image/png"))
    setup.script.dishes = []

    response = post_menu(setup.client, rid, ("b.png", PNG, "image/png"))

    assert response.status_code == 422
    assert listed_names(setup.client, rid) == ["Risoto cogumelos"]


def test_index_failure_returns_500_and_keeps_previous_menu(
    app: FastAPI, setup: Setup, tmp_path: Path
) -> None:
    """Cenário "Falha interna depois da extração": 500, e listagem e busca seguem com o cardápio anterior."""
    rid = new_restaurant(setup.client)
    setup.script.dishes = [dish("Risoto cogumelos")]
    post_menu(setup.client, rid, ("a.png", PNG, "image/png"))
    broken_store = DishIndexStore(tmp_path, FailingEmbeddings())
    setup.script.dishes = [dish("Salmão")]
    broken_service = MenuIngestionService(
        ScriptedExtractor(setup.script),
        MenuStructurer(RunnableLambda(lambda messages: MenuExtraction(dishes=setup.script.dishes))),
        broken_store,
    )
    app.dependency_overrides[get_ingestion_service] = lambda: broken_service

    response = post_menu(setup.client, rid, ("b.png", PNG, "image/png"))

    assert response.status_code == 500
    assert "cardápio anterior foi mantido" in response.json()["detail"]
    assert listed_names(setup.client, rid) == ["Risoto cogumelos"]
    assert setup.store.search(rid, "risoto")[0].score > 0


def test_llm_outage_returns_503_and_keeps_previous_menu(setup: Setup) -> None:
    """Groq indisponível: 503 com mensagem em português, e o cardápio anterior continua valendo."""
    rid = new_restaurant(setup.client)
    setup.script.dishes = [dish("Risoto cogumelos")]
    post_menu(setup.client, rid, ("a.png", PNG, "image/png"))
    setup.script.llm_error = APIConnectionError(request=httpx.Request("POST", "https://api.groq.com"))

    response = post_menu(setup.client, rid, ("b.png", PNG, "image/png"))

    assert response.status_code == 503
    assert "indisponível" in response.json()["detail"]
    assert listed_names(setup.client, rid) == ["Risoto cogumelos"]


def test_list_first_page(setup: Setup) -> None:
    """Cenário "Primeira página": 20 pratos e total 45."""
    rid = new_restaurant(setup.client)
    setup.script.dishes = [dish(f"Prato {i:02d}") for i in range(45)]
    post_menu(setup.client, rid, ("a.png", PNG, "image/png"))

    body = setup.client.get(f"/restaurants/{rid}/menu/dishes?page=1&page_size=20").json()

    assert len(body["items"]) == 20
    assert body["total"] == 45
    assert (body["page"], body["page_size"]) == (1, 20)
    assert body["items"][0]["name"] == "Prato 00"


def test_list_last_page(setup: Setup) -> None:
    """A última página traz só o que sobrou, na ordem do cardápio."""
    rid = new_restaurant(setup.client)
    setup.script.dishes = [dish(f"Prato {i:02d}") for i in range(45)]
    post_menu(setup.client, rid, ("a.png", PNG, "image/png"))

    body = setup.client.get(f"/restaurants/{rid}/menu/dishes?page=3&page_size=20").json()

    assert [item["name"] for item in body["items"]] == [f"Prato {i}" for i in range(40, 45)]


def test_list_defaults_to_page_one_with_twenty_items(setup: Setup) -> None:
    """Sem parâmetros, a listagem usa página 1 e 20 itens."""
    rid = new_restaurant(setup.client)

    body = setup.client.get(f"/restaurants/{rid}/menu/dishes").json()

    assert (body["page"], body["page_size"]) == (1, 20)


def test_list_for_restaurant_without_menu(setup: Setup) -> None:
    """Cenário "Restaurante sem cardápio": 200 com itens vazios e total 0."""
    rid = new_restaurant(setup.client)

    response = setup.client.get(f"/restaurants/{rid}/menu/dishes")

    assert response.status_code == 200
    assert response.json()["items"] == []
    assert response.json()["total"] == 0


def test_list_page_size_above_maximum(setup: Setup) -> None:
    """Cenário "page_size acima do máximo": 422."""
    rid = new_restaurant(setup.client)

    assert setup.client.get(f"/restaurants/{rid}/menu/dishes?page_size=500").status_code == 422


def test_list_for_missing_restaurant(setup: Setup) -> None:
    """Listar o cardápio de um restaurante inexistente dá 404."""
    assert setup.client.get("/restaurants/999/menu/dishes").status_code == 404


def test_list_does_not_show_other_restaurants_dishes(setup: Setup) -> None:
    """Cada restaurante só vê o próprio cardápio."""
    first = new_restaurant(setup.client)
    second = new_restaurant(setup.client)
    setup.script.dishes = [dish("Risoto cogumelos")]
    post_menu(setup.client, first, ("a.png", PNG, "image/png"))
    setup.script.dishes = [dish("Lasanha massa")]
    post_menu(setup.client, second, ("b.png", PNG, "image/png"))

    assert listed_names(setup.client, first) == ["Risoto cogumelos"]
    assert listed_names(setup.client, second) == ["Lasanha massa"]
    assert [hit.dish_id for hit in setup.store.search(first, "lasanha massa", k=10)] != [
        hit.dish_id for hit in setup.store.search(second, "lasanha massa", k=10)
    ]
