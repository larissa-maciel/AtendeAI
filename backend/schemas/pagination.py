from typing import Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PageParams(BaseModel):
    """Parâmetros de paginação aceitos por toda listagem da API."""

    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)

    @property
    def offset(self) -> int:
        """Quantidade de itens que ficam antes da página pedida."""
        return (self.page - 1) * self.page_size


class Page(BaseModel, Generic[T]):
    """Página de resultados devolvida por toda listagem da API."""

    items: list[T]
    total: int
    page: int
    page_size: int

    @classmethod
    def build(cls, items: list[T], total: int, params: PageParams) -> "Page[T]":
        """Monta a página a partir dos itens já recortados e do total sem paginação."""
        return cls(items=items, total=total, page=params.page, page_size=params.page_size)
