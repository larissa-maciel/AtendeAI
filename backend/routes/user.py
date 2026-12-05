from fastapi import APIRouter, Depends, status

from controllers.user import UserController
from core.admin_auth import require_admin_key
from routes.dependencies import DbSession, RestaurantDep, UserDep
from schemas import RestrictionsUpdateRequest, UserCreateRequest, UserResponse

router = APIRouter(
    prefix="/restaurants/{restaurant_id}/users", tags=["users"], dependencies=[Depends(require_admin_key)]
)


@router.post("", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(restaurant: RestaurantDep, request: UserCreateRequest, db: DbSession) -> UserResponse:
    """Cadastra um cliente no restaurante."""
    return UserController.create(restaurant, request, db)


@router.get("/{external_id}", response_model=UserResponse)
def get_user(user: UserDep) -> UserResponse:
    """Consulta um cliente do restaurante e as restrições atuais dele."""
    return UserController.get(user)


@router.put("/{external_id}/restrictions", response_model=UserResponse)
def update_restrictions(user: UserDep, request: RestrictionsUpdateRequest, db: DbSession) -> UserResponse:
    """Substitui a lista inteira de restrições do cliente."""
    return UserController.update_restrictions(user, request, db)
