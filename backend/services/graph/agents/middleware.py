from dataclasses import replace

from langchain.agents.middleware import ModelRequest, ModelResponse, dynamic_prompt, wrap_model_call
from langchain_core.messages import AIMessage, ToolMessage

from services.graph.limits import MAX_SEARCHES_PER_ATTEMPT, SEARCH_TOOL_NAME
from services.graph.prompts import render_assistant_prompt


@dynamic_prompt
def assistant_prompt(request: ModelRequest) -> str:
    """Monta o prompt de sistema do assistente com as restrições que estão no estado.

    O prompt é refeito a cada chamada ao modelo e nunca entra no histórico da
    conversa.
    """
    return render_assistant_prompt(request.state["restrictions"])


def trim_search_calls(response: ModelResponse, allowed: int) -> ModelResponse:
    """Mantém só as primeiras `allowed` chamadas de busca de cada mensagem do modelo.

    As chamadas descartadas também saem dos campos brutos do provedor, para que
    nenhuma fique sem a resposta correspondente da tool.
    """
    trimmed: list = []
    for message in response.result:
        if isinstance(message, AIMessage) and len(message.tool_calls) > allowed:
            extras = {
                key: value for key, value in message.additional_kwargs.items() if key != "tool_calls"
            }
            message = message.model_copy(
                update={
                    "tool_calls": message.tool_calls[:allowed],
                    "invalid_tool_calls": [],
                    "additional_kwargs": extras,
                }
            )
        trimmed.append(message)
    return replace(response, result=trimmed)


@wrap_model_call
def limit_searches(request: ModelRequest, handler) -> ModelResponse:
    """Limita as buscas de uma tentativa de resposta a `MAX_SEARCHES_PER_ATTEMPT`.

    Enquanto restar orçamento, as tools ficam ligadas ao modelo. Esgotado, o
    modelo é chamado sem tools e precisa responder; qualquer pedido de busca
    que ainda venha, ou que passe do que resta, é descartado. Cada tentativa
    começa numa execução nova do agente, então só as buscas dela são contadas.
    """
    used = sum(
        1
        for message in request.messages
        if isinstance(message, ToolMessage) and message.name == SEARCH_TOOL_NAME
    )
    remaining = max(MAX_SEARCHES_PER_ATTEMPT - used, 0)
    if remaining == 0:
        request = request.override(tools=[])
    response = handler(request)
    if isinstance(response, AIMessage):
        response = ModelResponse(result=[response])
    return trim_search_calls(response, remaining)
