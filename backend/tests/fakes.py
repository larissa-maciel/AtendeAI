from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field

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


class ScriptedChatModel(BaseChatModel):
    """Modelo de chat falso que devolve, em ordem, as mensagens combinadas no teste.

    Registra em `calls` cada chamada, com as mensagens recebidas e se havia
    tools ligadas. `bind_tools` devolve uma cópia que compartilha a fila de
    respostas e o registro, como acontece com o modelo real.
    """

    responses: list[AIMessage]
    calls: list[dict[str, Any]] = Field(default_factory=list)
    tools_bound: bool = False

    @property
    def _llm_type(self) -> str:
        """Identifica o modelo falso."""
        return "scripted"

    def bind_tools(self, tools: Sequence[Any], **kwargs: Any) -> "ScriptedChatModel":
        """Devolve uma cópia que registra as chamadas seguintes como feitas com tools."""
        return self.model_copy(update={"tools_bound": True})

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        """Registra a chamada e devolve a próxima resposta combinada."""
        self.calls.append({"tools": self.tools_bound, "messages": list(messages)})
        if not self.responses:
            raise AssertionError("O modelo falso foi chamado mais vezes do que o previsto.")
        return ChatResult(generations=[ChatGeneration(message=self.responses.pop(0))])


def ai_answer(text: str) -> AIMessage:
    """Mensagem do assistente com uma resposta final, sem pedido de busca."""
    return AIMessage(content=text)


def ai_search(query: str, call_id: str = "call-1", **extra_args: Any) -> AIMessage:
    """Mensagem do assistente pedindo uma busca no cardápio."""
    return AIMessage(
        content="",
        tool_calls=[{"name": "search_menu", "args": {"query": query, **extra_args}, "id": call_id}],
    )


def sign_customer_token(
    widget_secret: str,
    sub: str = "cli-ana",
    name: str = "Ana",
    restrictions: list[str] | None = None,
    expires_in: timedelta = timedelta(hours=1),
    omit: Sequence[str] = (),
) -> str:
    """Assina o token do cliente logado como o backend do restaurante faria, com o segredo do widget dele.

    `omit` lista as claims a tirar do token, para simular tokens sem `exp`,
    sem `sub`, sem nome ou sem restrições.
    """
    claims: dict[str, Any] = {
        "sub": sub,
        "name": name,
        "restrictions": ["sem lactose"] if restrictions is None else restrictions,
        "exp": int((datetime.now(UTC) + expires_in).timestamp()),
    }
    for claim in omit:
        claims.pop(claim)
    return jwt.encode(claims, widget_secret, algorithm="HS256")
