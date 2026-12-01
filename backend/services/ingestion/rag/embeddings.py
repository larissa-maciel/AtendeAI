from langchain_core.embeddings import Embeddings
from langchain_huggingface import HuggingFaceEmbeddings

from core.settings import settings

E5_DOCUMENT_PREFIX = "passage: "
E5_QUERY_PREFIX = "query: "


def encode_prefixes(model_name: str) -> tuple[str, str]:
    """Devolve os prefixos de documento e de consulta que o modelo exige.

    Os modelos da família e5 foram treinados com `passage: ` nos textos
    indexados e `query: ` nas perguntas; sem eles a qualidade da busca cai.
    Outros modelos não usam prefixo.
    """
    if "e5" in model_name.lower().split("/")[-1]:
        return E5_DOCUMENT_PREFIX, E5_QUERY_PREFIX
    return "", ""


def build_embeddings() -> Embeddings:
    """Carrega o modelo de embedding local configurado, em CPU e com vetores normalizados.

    O carregamento é caro (e baixa o modelo do Hugging Face na primeira vez),
    por isso deve ser feito uma única vez, na subida da aplicação, e a
    instância repassada a quem precisar. Os prefixos são aplicados na
    codificação e não fazem parte do texto do prato.
    """
    document_prefix, query_prefix = encode_prefixes(settings.embedding_model)
    document_kwargs: dict[str, object] = {"normalize_embeddings": True}
    query_kwargs: dict[str, object] = {"normalize_embeddings": True}
    if document_prefix:
        document_kwargs["prompt"] = document_prefix
        query_kwargs["prompt"] = query_prefix
    return HuggingFaceEmbeddings(
        model_name=settings.embedding_model,
        model_kwargs={"device": "cpu"},
        encode_kwargs=document_kwargs,
        query_encode_kwargs=query_kwargs,
    )
