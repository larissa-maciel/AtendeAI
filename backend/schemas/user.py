from pydantic import BaseModel, ConfigDict, Field

from schemas.fields import DisplayName, ExternalId, Restrictions


class UserCreateRequest(BaseModel):
    """Dados para cadastrar um cliente dentro de um restaurante."""

    external_id: ExternalId
    name: DisplayName
    restrictions: Restrictions = Field(default_factory=list)


class RestrictionsUpdateRequest(BaseModel):
    """Lista completa de restrições que substitui a atual do cliente."""

    restrictions: Restrictions


class UserResponse(BaseModel):
    """Cliente de um restaurante, com as restrições atuais."""

    model_config = ConfigDict(from_attributes=True)

    restaurant_id: int
    external_id: str
    name: str
    restrictions: list[str]
