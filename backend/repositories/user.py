from sqlalchemy.orm import Session
from typing import List

from models import User

class UserRepository:

    @staticmethod
    def save(db: Session, user: User) -> User:

        db.add(user)
        db.commit()
        db.refresh(user)

        return user
