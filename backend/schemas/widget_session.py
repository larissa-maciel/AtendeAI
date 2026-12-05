from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from schemas.fields import DisplayName, ExternalId, Restrictions

MAX_WIDGET_KEY_LENGTH = 64
MAX_CUSTOMER_TOKEN_LENGTH = 4096


class WidgetSessionCreateRequest(BaseModel):
    """Pedido de sessão do widget: a chave pública do restaurante e, se o cliente estiver logado no site, o token assinado pelo restaurante."""

    restaurant_key: str = Field(min_length=1, max_length=MAX_WIDGET_KEY_LENGTH)
    customer_token: str | None = Field(default=None, min_length=1, max_length=MAX_CUSTOMER_TOKEN_LENGTH)


class CustomerClaims(BaseModel):
    """Dados do cliente logado, lidos do token que o backend do restaurante assinou.

    `sub` é o `external_id` do cliente no sistema do restaurante. Nome e
    restrições seguem as mesmas regras do cadastro, e `exp` é obrigatório:
    um token sem validade valeria para sempre.
    """

    model_config = ConfigDict(extra="ignore")

    sub: ExternalId
    name: DisplayName
    restrictions: Restrictions
    exp: int


class WidgetUserResponse(BaseModel):
    """Cliente da sessão do widget: nome, restrições atuais e se é um convidado."""

    model_config = ConfigDict(from_attributes=True)

    name: str
    restrictions: list[str]
    is_guest: bool


class WidgetProfileResponse(BaseModel):
    """O restaurante e o cliente da sessão, lidos do banco no momento da consulta."""

    restaurant_name: str
    user: WidgetUserResponse


class WidgetSessionResponse(WidgetProfileResponse):
    """Sessão aberta: o token que o widget manda em `Authorization: Bearer` e até quando ele vale."""

    session_token: str
    expires_at: datetime
