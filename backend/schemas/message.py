from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from schemas.fields import MessageContent


class MessageCreateRequest(BaseModel):
    """Mensagem do cliente para o assistente.

    Sem `conversation_id`, uma conversa nova é criada. Com ele, a mensagem
    entra numa conversa que precisa ser do próprio cliente.
    """

    content: MessageContent
    conversation_id: int | None = Field(default=None, ge=1)


class MessageResponse(BaseModel):
    """Troca gravada: a mensagem do cliente e a resposta que ele recebeu."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    conversation_id: int
    user_message: str
    ai_message: str
    created_at: datetime
