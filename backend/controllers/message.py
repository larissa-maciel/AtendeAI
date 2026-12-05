import time

from langchain_core.runnables import Runnable
from sqlalchemy.orm import Session

from core.exceptions import NotFoundError
from models import Conversation, Message, User
from repositories import ConversationRepository, MessageRepository
from schemas import MessageCreateRequest, MessageResponse, Page, PageParams
from services.graph.state import GraphState, build_initial_state
from services.graph.utils.run_log import graph_run, log_event, log_run_finished

HISTORY_EXCHANGES = 10
CONVERSATION_NOT_FOUND_MESSAGE = "Conversa não encontrada."


class MessageController:
    """Casos de uso das mensagens de um cliente com o assistente."""

    @staticmethod
    def send(
        user: User,
        request: MessageCreateRequest,
        graph: Runnable[GraphState, GraphState],
        db: Session,
    ) -> MessageResponse:
        """Responde a mensagem do cliente com o grafo do assistente e grava a troca.

        As restrições e o restaurante vêm do cadastro do cliente, lidos do
        banco antes de qualquer chamada ao LLM; o texto da mensagem não os
        altera. Nada é gravado até o grafo terminar: se a Groq falhar, o erro
        sobe como `503` e a conversa não ganha uma troca pela metade. A conversa
        nova, quando é o caso, e a troca entram na mesma transação, e só a
        resposta entregue é gravada.

        A execução inteira fica dentro do contexto de log do grafo: toda linha
        da trilha leva o mesmo identificador, e o fechamento só é registrado
        depois da gravação, com os ids da conversa e da mensagem.
        """
        conversation = MessageController.resolve_conversation(user, request.conversation_id, db)
        history = MessageController.load_history(conversation, db)
        state = build_initial_state(user.restaurant_id, user.restrictions, history, request.content)
        with graph_run(user.restaurant_id, user.id):
            started = time.perf_counter()
            log_event(
                "run_started",
                restaurant=user.restaurant_id,
                user=user.id,
                history=len(history),
                restrictions=len(user.restrictions),
            )
            final_state = graph.invoke(state)
            final_answer = final_state["final_answer"]
            if not final_answer:
                raise RuntimeError("O grafo terminou sem uma resposta para entregar.")
            if conversation is None:
                conversation = ConversationRepository.add(db, Conversation(user_id=user.id))
            message = MessageRepository.add(
                db,
                Message(
                    conversation_id=conversation.id,
                    user_message=request.content,
                    ai_message=final_answer,
                ),
            )
            db.commit()
            db.refresh(message)
            log_run_finished(final_state, time.perf_counter() - started, conversation.id, message.id)
        return MessageResponse.model_validate(message)

    @staticmethod
    def resolve_conversation(user: User, conversation_id: int | None, db: Session) -> Conversation | None:
        """Devolve a conversa informada, que precisa ser do cliente, ou `None` para abrir uma nova."""
        if conversation_id is None:
            return None
        conversation = ConversationRepository.get_for_user(db, user.id, conversation_id)
        if conversation is None:
            raise NotFoundError(CONVERSATION_NOT_FOUND_MESSAGE)
        return conversation

    @staticmethod
    def load_history(conversation: Conversation | None, db: Session) -> list[tuple[str, str]]:
        """Carrega as 10 trocas mais recentes da conversa, da mais antiga para a mais nova."""
        if conversation is None:
            return []
        messages = MessageRepository.recent(db, conversation.id, HISTORY_EXCHANGES)
        return [(message.user_message, message.ai_message) for message in messages]

    @staticmethod
    def list_messages(
        conversation: Conversation, params: PageParams, db: Session
    ) -> Page[MessageResponse]:
        """Lista uma página das trocas da conversa, em ordem cronológica."""
        messages, total = MessageRepository.list_page(db, conversation.id, params)
        return Page[MessageResponse].build(
            [MessageResponse.model_validate(message) for message in messages], total, params
        )
