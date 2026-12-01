from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.exceptions import ConflictError
from models import Restaurant, User
from repositories import UserRepository
from schemas import RestrictionsUpdateRequest, UserCreateRequest, UserResponse

DUPLICATED_USER_MESSAGE = "Já existe um usuário com este external_id neste restaurante."


class UserController:
    """Casos de uso dos clientes de um restaurante."""

    @staticmethod
    def create(restaurant: Restaurant, request: UserCreateRequest, db: Session) -> UserResponse:
        """Cadastra um cliente no restaurante, recusando `external_id` repetido.

        A consulta prévia dá a resposta `409` no caso comum; a captura de
        `IntegrityError` cobre duas requisições simultâneas com o mesmo id,
        que passariam pela consulta antes de qualquer uma gravar.
        """
        if UserRepository.get_by_external_id(db, restaurant.id, request.external_id):
            raise ConflictError(DUPLICATED_USER_MESSAGE)
        user = User(
            restaurant_id=restaurant.id,
            external_id=request.external_id,
            name=request.name,
            restrictions=request.restrictions,
        )
        try:
            UserRepository.add(db, user)
            db.commit()
        except IntegrityError as error:
            db.rollback()
            raise ConflictError(DUPLICATED_USER_MESSAGE) from error
        db.refresh(user)
        return UserResponse.model_validate(user)

    @staticmethod
    def get(user: User) -> UserResponse:
        """Devolve o cliente já resolvido pela rota."""
        return UserResponse.model_validate(user)

    @staticmethod
    def update_restrictions(user: User, request: RestrictionsUpdateRequest, db: Session) -> UserResponse:
        """Substitui a lista inteira de restrições do cliente."""
        user.restrictions = request.restrictions
        db.commit()
        db.refresh(user)
        return UserResponse.model_validate(user)
