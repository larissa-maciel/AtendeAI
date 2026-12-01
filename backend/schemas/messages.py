from datetime import datetime

from pydantic import BaseModel, ConfigDict


class MessageBase(BaseModel):
    thread_id: str
    user_message: str
    conversation_id: int


class MessageRequest(MessageBase):
    pass


class MessageResponse(MessageBase):
    id: int
    ai_message: str | None
    create_at: datetime

    model_config = ConfigDict(from_attributes=True)
