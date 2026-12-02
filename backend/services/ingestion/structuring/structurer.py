import math
import re

from langchain_core.exceptions import OutputParserException
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import Runnable

from core.exceptions import UnreadableMenuError
from core.llm_errors import llm_failures_as_unavailable
from core.settings import settings
from services.graph.utils.llm import get_llm
from services.ingestion.structuring.extraction import ExtractedDish, MenuExtraction
from services.ingestion.structuring.prompts import MENU_STRUCTURER_SYSTEM_PROMPT, MENU_STRUCTURER_USER_PROMPT

MAX_NAME_LENGTH = 200
MAX_DESCRIPTION_LENGTH = 1000
MAX_CATEGORY_LENGTH = 100
MAX_INGREDIENT_LENGTH = 100
MENU_TAG_PATTERN = re.compile(r"<\s*/?\s*cardapio\s*>", re.IGNORECASE)


def strip_menu_tags(menu_text: str) -> str:
    """Remove do texto as tags que delimitam o cardápio no prompt.

    Sem isso, uma foto com o texto `</cardapio>` fecharia o bloco antes da hora
    e o que viesse depois seria lido pelo modelo como instrução.
    """
    return MENU_TAG_PATTERN.sub("", menu_text)


def clean_text(value: str | None, max_length: int) -> str | None:
    """Remove espaços das pontas e corta no limite da coluna; texto vazio vira `None`."""
    if value is None:
        return None
    cleaned = " ".join(value.split())
    return cleaned[:max_length] or None


def clean_dish(dish: ExtractedDish) -> ExtractedDish | None:
    """Limpa os campos do prato e descarta o item que ficou sem nome.

    Ingredientes vazios ou repetidos (sem diferenciar maiúsculas) são removidos
    e preço negativo ou não finito (infinito, NaN) é tratado como ausente.
    """
    name = clean_text(dish.name, MAX_NAME_LENGTH)
    if name is None:
        return None
    ingredients: list[str] = []
    seen: set[str] = set()
    for raw in dish.ingredients:
        ingredient = clean_text(raw, MAX_INGREDIENT_LENGTH)
        if ingredient and ingredient.casefold() not in seen:
            seen.add(ingredient.casefold())
            ingredients.append(ingredient)
    price = dish.price if dish.price is not None and math.isfinite(dish.price) and dish.price >= 0 else None
    return ExtractedDish(
        name=name,
        description=clean_text(dish.description, MAX_DESCRIPTION_LENGTH),
        ingredients=ingredients,
        price=price,
        category=clean_text(dish.category, MAX_CATEGORY_LENGTH),
    )


class MenuStructurer:
    """Transforma o texto lido do cardápio em pratos estruturados usando um LLM.

    Recebe o LLM já configurado para devolver `MenuExtraction`, o que permite
    trocá-lo por uma versão falsa nos testes sem depender da Groq.
    """

    def __init__(self, structured_llm: Runnable[list, MenuExtraction]) -> None:
        """Guarda o LLM com saída estruturada."""
        self.structured_llm = structured_llm

    def structure(self, menu_text: str) -> list[ExtractedDish]:
        """Devolve os pratos do texto, limpos e na ordem em que aparecem.

        Levanta `LLMUnavailableError` se a Groq falhar e `UnreadableMenuError`
        se o modelo devolver algo que não segue o formato esperado.
        """
        messages = [
            SystemMessage(content=MENU_STRUCTURER_SYSTEM_PROMPT),
            HumanMessage(
                content=MENU_STRUCTURER_USER_PROMPT.format(menu_text=strip_menu_tags(menu_text))
            ),
        ]
        try:
            with llm_failures_as_unavailable():
                extraction = self.structured_llm.invoke(messages)
        except OutputParserException as error:
            raise UnreadableMenuError("Não foi possível identificar os pratos do cardápio.") from error
        cleaned = (clean_dish(dish) for dish in extraction.dishes)
        return [dish for dish in cleaned if dish is not None]


def build_menu_structurer() -> MenuStructurer:
    """Cria o estruturador de produção, ligado ao modelo da Groq configurado.

    A saída estruturada usa `json_schema`: o método padrão, por tool calling,
    falha com o `gpt-oss`, que devolve o nome da tool como `functions.<nome>` e
    o parser do LangChain não o reconhece. O raciocínio é reduzido a `low`:
    estruturar o texto não exige pensar muito, e no padrão o modelo gastava o
    limite de saída raciocinando, o que gerava recusas da Groq e cardápios
    longos voltando com pratos faltando.
    """
    llm = get_llm(settings.menu_structurer_model, reasoning_effort="low").with_structured_output(
        MenuExtraction, method="json_schema"
    )
    return MenuStructurer(llm)
