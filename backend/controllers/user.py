from repositories import UserRepository
from fastapi import Depends
from schemas import UserRequest, UserResponse
from sqlalchemy.orm import Session
from data.database import get_db
from models import User

class UserController:
    @staticmethod
    def create_user(request: UserRequest, db: Session = Depends(get_db)):
        user = UserRepository.save(db, User(**request.model_dump()))
        return UserResponse.model_validate(user)
