from pydantic import BaseModel

from schemas.fields import Restrictions


class RestrictionsUpdateRequest(BaseModel):
    """Lista completa de restrições que substitui a atual do convidado do widget."""

    restrictions: Restrictions
