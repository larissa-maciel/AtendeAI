from decimal import Decimal

from sqlalchemy.orm import Session

from models import Dish, Restaurant
from repositories import DishRepository, RestaurantRepository
from schemas.pagination import PageParams


def create_restaurant(db: Session, name: str = "Cantina") -> Restaurant:
    """Cria um restaurante direto pelo repositório."""
    return RestaurantRepository.add(db, Restaurant(name=name))


def make_dishes(*names: str) -> list[Dish]:
    """Monta pratos com a posição igual à ordem dos nomes recebidos."""
    return [
        Dish(position=index, name=name, ingredients=["arroz"], price=Decimal("10.50"))
        for index, name in enumerate(names)
    ]


def test_replace_removes_previous_menu(db_session: Session) -> None:
    """O cardápio novo substitui por completo o anterior do mesmo restaurante."""
    restaurant = create_restaurant(db_session)
    DishRepository.replace_for_restaurant(db_session, restaurant.id, make_dishes("Risoto", "Pudim"))
    db_session.commit()

    DishRepository.replace_for_restaurant(db_session, restaurant.id, make_dishes("Lasanha"))
    db_session.commit()

    assert [dish.name for dish in DishRepository.list_all(db_session, restaurant.id)] == ["Lasanha"]


def test_replace_keeps_other_restaurants_untouched(db_session: Session) -> None:
    """Trocar o cardápio de um restaurante não mexe no cardápio de outro."""
    first = create_restaurant(db_session, "Cantina")
    second = create_restaurant(db_session, "Bistrô")
    DishRepository.replace_for_restaurant(db_session, first.id, make_dishes("Risoto"))
    DishRepository.replace_for_restaurant(db_session, second.id, make_dishes("Pizza"))
    db_session.commit()

    DishRepository.replace_for_restaurant(db_session, first.id, make_dishes("Lasanha"))
    db_session.commit()

    assert [dish.name for dish in DishRepository.list_all(db_session, second.id)] == ["Pizza"]


def test_rollback_restores_previous_menu(db_session: Session) -> None:
    """Desfazer a transação devolve o cardápio anterior intacto."""
    restaurant = create_restaurant(db_session)
    DishRepository.replace_for_restaurant(db_session, restaurant.id, make_dishes("Risoto", "Pudim"))
    db_session.commit()

    DishRepository.replace_for_restaurant(db_session, restaurant.id, make_dishes("Lasanha"))
    db_session.rollback()

    assert [dish.name for dish in DishRepository.list_all(db_session, restaurant.id)] == ["Risoto", "Pudim"]


def test_list_page_follows_menu_order_and_reports_total(db_session: Session) -> None:
    """A página segue a ordem do cardápio e o total conta todos os pratos."""
    restaurant = create_restaurant(db_session)
    names = [f"Prato {index:02d}" for index in range(45)]
    DishRepository.replace_for_restaurant(db_session, restaurant.id, make_dishes(*names))
    db_session.commit()

    items, total = DishRepository.list_page(db_session, restaurant.id, PageParams(page=3, page_size=20))

    assert total == 45
    assert [dish.name for dish in items] == names[40:]


def test_list_page_for_restaurant_without_menu(db_session: Session) -> None:
    """Restaurante sem cardápio devolve lista vazia e total zero."""
    restaurant = create_restaurant(db_session)

    items, total = DishRepository.list_page(db_session, restaurant.id, PageParams())

    assert items == []
    assert total == 0


def test_get_many_keeps_requested_order(db_session: Session) -> None:
    """A busca por ids devolve os pratos na ordem pedida, não na ordem do cardápio."""
    restaurant = create_restaurant(db_session)
    dishes = DishRepository.replace_for_restaurant(
        db_session, restaurant.id, make_dishes("Risoto", "Pudim", "Lasanha")
    )
    db_session.commit()
    ids = [dishes[2].id, dishes[0].id, dishes[1].id]

    found = DishRepository.get_many(db_session, restaurant.id, ids)

    assert [dish.name for dish in found] == ["Lasanha", "Risoto", "Pudim"]


def test_get_many_ignores_ids_from_other_restaurants(db_session: Session) -> None:
    """Ids de pratos de outro restaurante nunca são devolvidos."""
    first = create_restaurant(db_session, "Cantina")
    second = create_restaurant(db_session, "Bistrô")
    own = DishRepository.replace_for_restaurant(db_session, first.id, make_dishes("Risoto"))
    foreign = DishRepository.replace_for_restaurant(db_session, second.id, make_dishes("Pizza"))
    db_session.commit()

    found = DishRepository.get_many(db_session, first.id, [foreign[0].id, own[0].id])

    assert [dish.name for dish in found] == ["Risoto"]


def test_price_keeps_two_decimal_places(db_session: Session) -> None:
    """O preço é guardado como decimal, sem erro de arredondamento."""
    restaurant = create_restaurant(db_session)
    dishes = DishRepository.replace_for_restaurant(db_session, restaurant.id, make_dishes("Risoto"))
    db_session.commit()
    db_session.refresh(dishes[0])

    assert dishes[0].price == Decimal("10.50")


def test_restaurant_ids_with_menu(db_session: Session) -> None:
    """Só restaurantes com ao menos um prato aparecem na lista de reindexação."""
    with_menu = create_restaurant(db_session, "Cantina")
    create_restaurant(db_session, "Sem cardápio")
    DishRepository.replace_for_restaurant(db_session, with_menu.id, make_dishes("Risoto"))
    db_session.commit()

    assert DishRepository.restaurant_ids_with_menu(db_session) == [with_menu.id]
