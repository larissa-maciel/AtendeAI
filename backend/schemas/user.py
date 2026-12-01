from pydantic import BaseModel, ConfigDict

class UserBase(BaseModel):
    name: str
    preferences: str

class UserRequest(UserBase):
    ...

class UserResponse(UserBase):
    id: int

    model_config = ConfigDict(from_attributes=True)
