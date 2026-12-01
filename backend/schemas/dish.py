from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, PlainSerializer

PriceNumber = Annotated[Decimal, PlainSerializer(float, return_type=float, when_used="json")]


class DishResponse(BaseModel):
    """Prato do cardápio atual de um restaurante.

    O preço sai como número no JSON (por exemplo, 52.0), não como texto, e
    fica `null` quando o cardápio não o informa.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    position: int
    name: str
    description: str | None
    ingredients: list[str]
    price: PriceNumber | None
    category: str | None
