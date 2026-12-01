from decimal import Decimal

from models import Dish
from services.ingestion.rag import dish_to_text


def test_full_dish_text() -> None:
    """O texto traz nome, categoria, descrição e ingredientes, nessa ordem."""
    dish = Dish(
        name="Risoto de cogumelos",
        category="Principais",
        description="Cremoso e finalizado na hora",
        ingredients=["arroz arbóreo", "shiitake", "parmesão"],
        price=Decimal("52.00"),
    )

    assert dish_to_text(dish) == (
        "Risoto de cogumelos. Categoria: Principais. Cremoso e finalizado na hora. "
        "Ingredientes: arroz arbóreo, shiitake, parmesão"
    )


def test_minimal_dish_text_is_only_the_name() -> None:
    """Sem os campos opcionais, o texto é só o nome do prato."""
    assert dish_to_text(Dish(name="Pudim", ingredients=[])) == "Pudim"


def test_price_is_not_part_of_the_text() -> None:
    """O preço não entra no texto indexado."""
    text = dish_to_text(Dish(name="Pudim", ingredients=[], price=Decimal("15.00")))

    assert "15" not in text
