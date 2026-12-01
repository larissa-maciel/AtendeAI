from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from controllers.message import MessageController
from data.database import get_db
from schemas import MessageRequest, MessageResponse

router = APIRouter(prefix="/messages", tags=["messages"])


@router.post("", response_model=MessageResponse, status_code=status.HTTP_201_CREATED)
def send_message(request: MessageRequest, db: Session = Depends(get_db)):
    return MessageController.create_message(request, db)