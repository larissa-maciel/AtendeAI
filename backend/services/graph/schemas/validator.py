from pydantic import BaseModel, Field


class ValidationResult(BaseModel):
    """Veredito do validador sobre o rascunho de resposta do assistente.

    `respect` só é verdadeiro quando todas as checagens passaram. Reprovado,
    `violations` lista cada problema encontrado e `feedback` diz ao assistente,
    de forma objetiva, como corrigir a resposta.
    """

    respect: bool = Field(description="Verdadeiro somente se a resposta passou em todas as checagens.")
    feedback: str | None = Field(
        default=None,
        description="Instrução curta para o assistente corrigir a resposta; vazio quando aprovada.",
    )
    violations: list[str] = Field(
        default_factory=list,
        description="Cada problema encontrado, indicando o prato e o motivo; vazio quando aprovada.",
    )
