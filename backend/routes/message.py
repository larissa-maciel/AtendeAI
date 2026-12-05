from fastapi import APIRouter, Depends, status

from controllers.message import MessageController
from core.admin_auth import require_admin_key
from routes.dependencies import AssistantGraphDep, ConversationDep, DbSession, PageQuery, UserDep
from schemas import MessageCreateRequest, MessageResponse, Page

router = APIRouter(
    prefix="/restaurants/{restaurant_id}/users/{external_id}",
    tags=["messages"],
    dependencies=[Depends(require_admin_key)],
)


@router.post("/messages", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
def send_message(
    user: UserDep,
    request: MessageCreateRequest,
    graph: AssistantGraphDep,
    db: DbSession,
) -> MessageResponse:
    """Envia uma mensagem do cliente ao assistente e devolve a resposta.

    Sem `conversation_id`, abre uma conversa nova. A rota é síncrona de
    propósito: o grafo chama o LLM de forma bloqueante, e assim roda fora do
    laço de eventos.
    """
    return MessageController.send(user, request, graph, db)


@router.get("/conversations/{conversation_id}/messages", response_model=Page[MessageResponse])
def list_messages(
    conversation: ConversationDep, params: PageQuery, db: DbSession
) -> Page[MessageResponse]:
    """Lista, paginadas e em ordem cronológica, as trocas de uma conversa do cliente."""
    return MessageController.list_messages(conversation, params, db)
