from pydantic import BaseModel, ConfigDict, Field

from schemas.fields import DisplayName, WidgetOrigins


class RestaurantCreateRequest(BaseModel):
    """Dados para cadastrar um restaurante, com as origens em que o widget dele pode rodar."""

    name: DisplayName
    widget_allowed_origins: WidgetOrigins = Field(default_factory=list)


class RestaurantResponse(BaseModel):
    """Restaurante cadastrado, com a chave pública do widget e as origens permitidas.

    Nunca traz o segredo do widget: ele só aparece na resposta do cadastro.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    widget_key: str
    widget_allowed_origins: list[str]


class RestaurantCreatedResponse(RestaurantResponse):
    """Resposta do cadastro: os dados do restaurante e o segredo do widget, mostrado só aqui.

    O segredo fica com o backend do restaurante, que o usa para assinar o
    token do cliente logado. Ele nunca deve ir para o navegador.
    """

    widget_secret: str


class WidgetOriginsUpdateRequest(BaseModel):
    """Lista nova e completa das origens em que o widget do restaurante pode rodar; vazia, nenhuma é aceita."""

    widget_allowed_origins: WidgetOrigins
