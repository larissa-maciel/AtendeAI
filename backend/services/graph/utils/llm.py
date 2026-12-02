from typing import Literal

from langchain_groq import ChatGroq

from core.settings import settings


def get_llm(
    model: str,
    temperature: float = 0.0,
    reasoning_effort: Literal["low", "medium", "high"] | None = None,
) -> ChatGroq:
    """Cria um cliente de chat da Groq para o modelo informado.

    Usa o timeout configurado e uma única nova tentativa: se a Groq continuar
    falhando, o erro sobe para quem chamou, que o transforma em `503`.

    O `reasoning_effort` limita quanto o modelo raciocina antes de responder.
    Tarefas de extração, que só copiam e organizam o texto recebido, devem usar
    `"low"`: no padrão o modelo gasta o limite de saída raciocinando e devolve
    uma geração vazia (a Groq responde 400) ou um JSON com pratos faltando.
    """
    return ChatGroq(
        model=model,
        api_key=settings.groq_api_key,
        temperature=temperature,
        timeout=settings.llm_timeout_seconds,
        max_retries=1,
        reasoning_effort=reasoning_effort,
    )
