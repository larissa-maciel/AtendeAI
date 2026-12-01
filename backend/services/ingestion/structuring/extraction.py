from pydantic import BaseModel, Field


class ExtractedDish(BaseModel):
    """Prato identificado pelo LLM no texto lido do cardápio.

    Só `name` é obrigatório: o que a foto não traz fica vazio. O preço é um
    número simples (ex.: 52.0), sem símbolo de moeda.
    """

    name: str = Field(description="Nome do prato exatamente como aparece no cardápio.")
    description: str | None = Field(
        default=None, description="Descrição escrita no cardápio, se houver."
    )
    ingredients: list[str] = Field(
        default_factory=list,
        description="Ingredientes que estão escritos no cardápio. Vazio se nenhum for citado.",
    )
    price: float | None = Field(
        default=None, description="Preço como número com ponto decimal, sem símbolo de moeda."
    )
    category: str | None = Field(
        default=None, description="Seção do cardápio onde o prato aparece (ex.: Sobremesas)."
    )


class MenuExtraction(BaseModel):
    """Resultado da leitura estruturada de um cardápio inteiro."""

    dishes: list[ExtractedDish] = Field(
        default_factory=list, description="Itens do cardápio, na ordem em que aparecem."
    )
