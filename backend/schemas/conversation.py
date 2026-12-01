from pydantic import BaseModel, ConfigDict

class ConversationBase(BaseModel):
    user_id: int

class ConversationRequest(ConversationBase):
    ...

class ConversationResponse(ConversationBase):
    id: int

    model_config = ConfigDict(from_attributes=True)
