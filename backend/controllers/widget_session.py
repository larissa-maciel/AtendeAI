from datetime import UTC, datetime

from sqlalchemy.orm import Session

from core.exceptions import ForbiddenError, UnauthorizedError
from models import Restaurant, User
from repositories import RestaurantRepository
from schemas import (
    RestrictionsUpdateRequest,
    WidgetProfileResponse,
    WidgetSessionCreateRequest,
    WidgetSessionResponse,
    WidgetUserResponse,
)
from services.widget import (
    WidgetSessionSigner,
    create_guest,
    ensure_origin_allowed,
    upsert_customer,
    verify_customer_token,
)

INVALID_WIDGET_KEY_MESSAGE = "Chave do widget inválida."
RESTRICTIONS_FROM_REGISTRY_MESSAGE = (
    "As restrições deste cliente vêm do cadastro no restaurante e não podem ser alteradas pelo chat."
)


class WidgetSessionController:
    """Casos de uso da sessão do widget: abrir a sessão, consultar o cliente e trocar as restrições do convidado."""

    @staticmethod
    def open(
        request: WidgetSessionCreateRequest,
        origin: str | None,
        signer: WidgetSessionSigner,
        db: Session,
    ) -> WidgetSessionResponse:
        """Abre a sessão de um convidado ou do cliente identificado pelo token do restaurante.

        A chave pública escolhe o restaurante, e a origem é conferida antes de
        qualquer cliente ser criado. Sem `customer_token`, nasce um convidado.
        Com ele, o cliente é criado ou atualizado a partir do token, e a sessão
        não dura mais que o próprio token.
        """
        restaurant = RestaurantRepository.get_by_widget_key(db, request.restaurant_key)
        if restaurant is None:
            raise UnauthorizedError(INVALID_WIDGET_KEY_MESSAGE)
        ensure_origin_allowed(origin, restaurant)
        if request.customer_token is None:
            user = create_guest(db, restaurant.id)
            not_after = None
        else:
            claims = verify_customer_token(request.customer_token, restaurant.widget_secret)
            user = upsert_customer(db, restaurant.id, claims)
            not_after = datetime.fromtimestamp(claims.exp, UTC)
        db.commit()
        db.refresh(user)
        session = signer.issue(restaurant.id, user.id, not_after=not_after)
        profile = WidgetSessionController.build_profile(restaurant, user)
        return WidgetSessionResponse(
            **profile.model_dump(),
            session_token=session.token,
            expires_at=session.expires_at,
        )

    @staticmethod
    def profile(restaurant: Restaurant, user: User) -> WidgetProfileResponse:
        """Devolve o restaurante e o cliente da sessão, com as restrições lidas do banco agora."""
        return WidgetSessionController.build_profile(restaurant, user)

    @staticmethod
    def replace_restrictions(
        restaurant: Restaurant, user: User, request: RestrictionsUpdateRequest, db: Session
    ) -> WidgetProfileResponse:
        """Substitui a lista inteira de restrições do convidado.

        O cliente identificado recebe `403`: as restrições dele vêm do cadastro
        no restaurante, a cada entrada, e o chat não é um segundo lugar para
        escrever o mesmo dado de saúde.
        """
        if not user.is_guest:
            raise ForbiddenError(RESTRICTIONS_FROM_REGISTRY_MESSAGE)
        user.restrictions = request.restrictions
        db.commit()
        db.refresh(user)
        return WidgetSessionController.build_profile(restaurant, user)

    @staticmethod
    def build_profile(restaurant: Restaurant, user: User) -> WidgetProfileResponse:
        """Monta a resposta com o nome do restaurante e os dados do cliente."""
        return WidgetProfileResponse(restaurant_name=restaurant.name, user=WidgetUserResponse.model_validate(user))
