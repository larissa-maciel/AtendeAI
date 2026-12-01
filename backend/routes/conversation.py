from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from controllers.conversation import ConversationController
from data.database import get_db
from schemas import ConversationRequest, ConversationResponse, MessageResponse

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.post("", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
def create_conversation(
    request: ConversationRequest,
    db: Session = Depends(get_db),
):
    return ConversationController.create_conversation(request, db)


@router.get("/{conversation_id}/messages", response_model=list[MessageResponse])
def get_messages(conversation_id: int, db: Session = Depends(get_db)):
    return ConversationController.get_messages(conversation_id, db)