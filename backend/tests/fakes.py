from langchain_core.embeddings import Embeddings

VOCABULARY = (
    "risoto",
    "cogumelos",
    "massa",
    "lasanha",
    "pudim",
    "doce",
    "queijo",
    "carne",
    "salmão",
    "tomate",
)


class KeywordEmbeddings(Embeddings):
    """Embeddings falsos por palavras-chave: um vetor com a contagem de cada palavra do vocabulário.

    Dão similaridade de verdade (textos com as mesmas palavras ficam próximos)
    sem baixar modelo. A última coordenada é fixa, para que nenhum texto vire
    um vetor zerado.
    """

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Gera o vetor de cada texto."""
        return [self.embed_query(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        """Conta as palavras do vocabulário que aparecem no texto."""
        lowered = text.lower()
        return [float(lowered.count(word)) for word in VOCABULARY] + [0.01]


class FailingEmbeddings(Embeddings):
    """Embeddings que sempre falham, para simular o modelo caindo no meio da indexação."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Levanta erro ao indexar."""
        raise RuntimeError("falha simulada ao gerar embeddings")

    def embed_query(self, text: str) -> list[float]:
        """Levanta erro ao buscar."""
        raise RuntimeError("falha simulada ao gerar embeddings")


class OtherDimensionEmbeddings(Embeddings):
    """Embeddings com dimensão diferente da dos falsos por palavra, como um modelo trocado."""

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Gera um vetor de 3 dimensões por texto."""
        return [[1.0, 0.0, 0.5] for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        """Gera um vetor de 3 dimensões."""
        return [1.0, 0.0, 0.5]
