import pytest

from services.ingestion.rag import encode_prefixes


@pytest.mark.parametrize(
    "model_name",
    [
        "intfloat/multilingual-e5-small",
        "intfloat/multilingual-e5-base",
        "intfloat/e5-large-v2",
        "INTFLOAT/Multilingual-E5-Large",
    ],
)
def test_e5_models_use_passage_and_query_prefixes(model_name: str) -> None:
    """A família e5 exige `passage: ` nos documentos e `query: ` nas consultas."""
    assert encode_prefixes(model_name) == ("passage: ", "query: ")


@pytest.mark.parametrize(
    "model_name",
    ["BAAI/bge-m3", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2", "Qwen/Qwen3-Embedding-0.6B"],
)
def test_other_models_use_no_prefix(model_name: str) -> None:
    """Modelos que não são e5 não recebem prefixo."""
    assert encode_prefixes(model_name) == ("", "")


def test_e5_in_the_organization_name_does_not_trigger_prefixes() -> None:
    """Só o nome do modelo conta, não o da organização: `e5lab/other-model` não é e5."""
    assert encode_prefixes("e5lab/other-model") == ("", "")
