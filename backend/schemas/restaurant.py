from pydantic import BaseModel, ConfigDict

from schemas.fields import DisplayName


class RestaurantCreateRequest(BaseModel):
    """Dados para cadastrar um restaurante."""

    name: DisplayName


class RestaurantResponse(BaseModel):
    """Restaurante cadastrado."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
