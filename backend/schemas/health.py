from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Estado da API: `ok` quando ela já está pronta para receber requisições."""

    status: Literal["ok"]
