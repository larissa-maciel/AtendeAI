from dataclasses import dataclass


@dataclass(frozen=True)
class DemoCustomer:
    """Cliente de teste da demonstração, como o sistema de um restaurante o teria cadastrado.

    Ele não é gravado pelo seed: nasce na primeira entrada pelo widget, a partir
    do token assinado, como um cliente de um restaurante real.
    """

    external_id: str
    name: str
    restrictions: tuple[str, ...]

    @property
    def label(self) -> str:
        """Texto do seletor "Entrar como…" da página de demonstração."""
        return f"{self.name} ({', '.join(self.restrictions)})"


DEMO_CUSTOMERS = (
    DemoCustomer("cli-ana", "Ana", ("sem lactose",)),
    DemoCustomer("cli-bruno", "Bruno", ("alergia a amendoim",)),
    DemoCustomer("cli-carla", "Carla", ("vegetariano",)),
)
