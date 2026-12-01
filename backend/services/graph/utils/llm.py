from langchain_groq import ChatGroq

from core.settings import settings


def get_llm(model: str, temperature: float = 0.0) -> ChatGroq:
    """Cria um cliente de chat da Groq para o modelo informado.

    Usa o timeout configurado e uma única nova tentativa: se a Groq continuar
    falhando, o erro sobe para quem chamou, que o transforma em `503`.
    """
    return ChatGroq(
        model=model,
        api_key=settings.groq_api_key,
        temperature=temperature,
        timeout=settings.llm_timeout_seconds,
        max_retries=1,
    )
