from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from controllers.user import UserController
from data.database import get_db
from schemas import UserRequest, UserResponse

router = APIRouter(prefix="/users", tags=["users"])


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(request: UserRequest, db: Session = Depends(get_db)):
    return UserController.create_user(request, db)