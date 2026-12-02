from services.graph.utils.llm import get_llm


def test_get_llm_leaves_reasoning_effort_unset_by_default() -> None:
    """Sem pedido explícito, o raciocínio fica no padrão do modelo."""
    assert get_llm("openai/gpt-oss-20b").reasoning_effort is None


def test_get_llm_passes_reasoning_effort_to_the_client() -> None:
    """O esforço de raciocínio pedido chega ao cliente da Groq."""
    assert get_llm("openai/gpt-oss-20b", reasoning_effort="low").reasoning_effort == "low"
