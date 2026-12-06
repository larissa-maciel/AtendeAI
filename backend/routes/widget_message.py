from fastapi import APIRouter, status

from controllers.message import MessageController
from routes.dependencies import AssistantGraphDep, DbSession, PageQuery
from routes.widget_dependencies import WidgetContextDep, WidgetConversationDep
from schemas import MessageCreateRequest, MessageResponse, Page

router = APIRouter(prefix="/widget", tags=["widget"])


@router.post("/messages", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
def send_message(
    context: WidgetContextDep,
    request: MessageCreateRequest,
    graph: AssistantGraphDep,
    db: DbSession,
) -> MessageResponse:
    """Envia a mensagem do cliente da sessão ao assistente e devolve a resposta aprovada.

    Sem `conversation_id`, abre uma conversa nova. O caso de uso é o mesmo de
    sempre: restrições lidas do banco, validação antes da entrega, resposta
    segura e `503` na falha da Groq. A sessão é resolvida antes do grafo, então
    uma requisição sem sessão nunca chega ao LLM. A rota é síncrona de
    propósito: o grafo chama o LLM de forma bloqueante, e assim roda fora do
    laço de eventos.
    """
    return MessageController.send(context.user, request, graph, db)


@router.get("/conversations/{conversation_id}/messages", response_model=Page[MessageResponse])
def list_messages(conversation: WidgetConversationDep, params: PageQuery, db: DbSession) -> Page[MessageResponse]:
    """Lista, paginadas e em ordem cronológica, as trocas de uma conversa do cliente da sessão."""
    return MessageController.list_messages(conversation, params, db)
