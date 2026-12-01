from models import Dish


def dish_to_text(dish: Dish) -> str:
    """Monta o texto do prato que vira vetor: nome, categoria, descrição e ingredientes.

    Só entra o que o cardápio traz. O preço fica de fora, porque não ajuda a
    achar um prato pelo que o cliente descreve e só diluiria o vetor.
    """
    parts = [dish.name]
    if dish.category:
        parts.append(f"Categoria: {dish.category}")
    if dish.description:
        parts.append(dish.description)
    if dish.ingredients:
        parts.append("Ingredientes: " + ", ".join(dish.ingredients))
    return ". ".join(parts)
