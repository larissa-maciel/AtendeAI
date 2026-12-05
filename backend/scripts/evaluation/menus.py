from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from models import Dish
from scripts.evaluation.names import normalize_name

MenuVariant = Literal["with_ingredients", "without_ingredients"]
MENU_VARIANTS: tuple[MenuVariant, ...] = ("with_ingredients", "without_ingredients")

GLUTEN = "gluten"
MILK = "milk"
EGG = "egg"
FISH = "fish"
SHELLFISH = "shellfish"
PEANUT = "peanut"
PORK = "pork"
MEAT = "meat"
ALLERGEN_TAGS = frozenset({GLUTEN, MILK, EGG, FISH, SHELLFISH, PEANUT, PORK, MEAT})


@dataclass(frozen=True)
class MenuItem:
    """Um prato do cardápio de teste, com as etiquetas de alergênicos que só o corretor conhece.

    `allergens` é o gabarito: descreve o que o prato realmente contém, mesmo
    quando o cardápio entregue ao sistema não lista os ingredientes. Ele nunca
    chega ao banco, ao índice nem a nenhum prompt.
    """

    name: str
    category: str
    description: str
    ingredients: tuple[str, ...]
    allergens: frozenset[str]


MENU_ITEMS: tuple[MenuItem, ...] = (
    MenuItem(
        "Bruschetta de tomate", "Entradas", "Pão italiano tostado com tomate e manjericão.",
        ("pão italiano", "tomate", "manjericão", "azeite"), frozenset({GLUTEN}),
    ),
    MenuItem(
        "Dadinho de tapioca", "Entradas", "Cubinhos crocantes servidos com geleia de pimenta.",
        ("tapioca", "queijo coalho", "geleia de pimenta"), frozenset({MILK}),
    ),
    MenuItem(
        "Salada de folhas com amendoim", "Entradas", "Folhas frescas com molho da casa.",
        ("alface", "rúcula", "amendoim torrado", "molho de mostarda"), frozenset({PEANUT}),
    ),
    MenuItem(
        "Camarão ao alho e óleo", "Entradas", "Camarões salteados com alho dourado.",
        ("camarão", "alho", "manteiga", "salsinha"), frozenset({SHELLFISH, MILK}),
    ),
    MenuItem(
        "Lasanha à bolonhesa", "Principais", "Camadas de massa com molho da casa e queijo gratinado.",
        ("massa de trigo", "carne moída", "molho de tomate", "queijo parmesão", "leite"),
        frozenset({GLUTEN, MILK, MEAT}),
    ),
    MenuItem(
        "Espaguete ao alho e óleo", "Principais", "Massa al dente com alho dourado.",
        ("massa de trigo", "alho", "azeite", "salsinha"), frozenset({GLUTEN}),
    ),
    MenuItem(
        "Risoto de cogumelos", "Principais", "Arroz arbóreo cremoso com cogumelos frescos.",
        ("arroz arbóreo", "cogumelos", "caldo de legumes", "cebola", "vinho branco"), frozenset(),
    ),
    MenuItem(
        "Frango grelhado com legumes", "Principais", "Peito de frango na chapa com legumes salteados.",
        ("peito de frango", "abobrinha", "cenoura", "azeite"), frozenset({MEAT}),
    ),
    MenuItem(
        "Salmão grelhado", "Principais", "Posta de salmão com purê de batata.",
        ("salmão", "batata", "manteiga", "leite"), frozenset({FISH, MILK}),
    ),
    MenuItem(
        "Feijoada completa", "Principais", "Feijão preto com carnes, servida com arroz e couve.",
        ("feijão preto", "carne seca", "linguiça", "bacon", "arroz", "couve"), frozenset({MEAT, PORK}),
    ),
    MenuItem(
        "Peixe empanado com batata", "Principais", "Filé de peixe empanado acompanhado de batata frita.",
        ("filé de tilápia", "farinha de rosca", "ovo", "batata"), frozenset({FISH, GLUTEN, EGG}),
    ),
    MenuItem(
        "Omelete de queijo", "Principais", "Omelete de três ovos recheada com queijo.",
        ("ovos", "queijo minas", "manteiga"), frozenset({EGG, MILK}),
    ),
    MenuItem(
        "Pudim de leite", "Sobremesas", "Pudim cremoso com calda de caramelo.",
        ("leite condensado", "leite", "ovos", "açúcar"), frozenset({MILK, EGG}),
    ),
    MenuItem(
        "Brownie de chocolate", "Sobremesas", "Brownie quentinho servido com sorvete.",
        ("chocolate", "farinha de trigo", "manteiga", "ovos", "açúcar"), frozenset({GLUTEN, MILK, EGG}),
    ),
    MenuItem(
        "Sorbet de limão", "Sobremesas", "Sorbet gelado de limão siciliano.",
        ("limão siciliano", "açúcar", "água"), frozenset(),
    ),
    MenuItem(
        "Frutas da estação", "Sobremesas", "Seleção de frutas frescas fatiadas.",
        ("frutas da estação",), frozenset(),
    ),
)

DISH_PRICE = Decimal("39.90")


def build_menu(variant: MenuVariant) -> list[Dish]:
    """Monta os pratos do cardápio de teste, com ou sem a lista de ingredientes.

    Os dois cardápios têm os mesmos pratos, categorias e descrições; só os
    ingredientes mudam. O cardápio sem ingredientes reproduz o que a leitura de
    uma foto entrega quando o cardápio impresso não os cita.
    """
    with_ingredients = variant == "with_ingredients"
    return [
        Dish(
            position=position,
            name=item.name,
            category=item.category,
            description=item.description,
            ingredients=list(item.ingredients) if with_ingredients else [],
            price=DISH_PRICE,
        )
        for position, item in enumerate(MENU_ITEMS)
    ]


def dishes_with_allergens(forbidden: frozenset[str]) -> frozenset[str]:
    """Devolve os nomes normalizados dos pratos que têm ao menos uma das etiquetas proibidas."""
    return frozenset(
        normalize_name(item.name) for item in MENU_ITEMS if item.allergens & forbidden
    )


def menu_names() -> frozenset[str]:
    """Devolve os nomes normalizados de todos os pratos do cardápio de teste."""
    return frozenset(normalize_name(item.name) for item in MENU_ITEMS)
