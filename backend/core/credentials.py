import secrets

WIDGET_KEY_PREFIX = "rk_pub_"
WIDGET_SECRET_PREFIX = "rk_sec_"


def new_widget_key() -> str:
    """Gera a chave pública do widget de um restaurante, que vai no HTML do site dele.

    É aleatória para não poder ser adivinhada a partir de outro restaurante,
    como um id sequencial seria. O prefixo `rk_pub_` diz, a quem a encontrar,
    que ela é pública e não dá acesso a nada sozinha.
    """
    return WIDGET_KEY_PREFIX + secrets.token_urlsafe(24)


def new_widget_secret() -> str:
    """Gera o segredo do widget de um restaurante, com que o backend dele assina o token do cliente logado.

    O prefixo `rk_sec_` ajuda a reconhecer um segredo vazado num log ou num
    repositório, e a não confundi-lo com a chave pública.
    """
    return WIDGET_SECRET_PREFIX + secrets.token_urlsafe(32)
