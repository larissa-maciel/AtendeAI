from collections.abc import Sequence

from starlette.middleware.cors import CORSMiddleware
from starlette.types import ASGIApp, Receive, Scope, Send


class PrefixCORSMiddleware:
    """Libera o CORS só para as rotas sob um prefixo, como `/widget`.

    O widget roda na página do restaurante, em outro endereço, e o navegador
    só entrega a resposta da API à página se ela vier com os headers de CORS.
    As rotas de `/restaurants` não devem ter esses headers: sem eles, o
    navegador bloqueia o preflight e uma página qualquer aberta no navegador
    do operador não consegue chamá-las.

    A origem é liberada para qualquer site (`*`) e sem cookies: quem decide se
    a origem pode usar o widget é a lista de origens de cada restaurante,
    conferida nas próprias rotas. Envolver a aplicação por prefixo, em vez de
    montar uma subaplicação em `/widget`, mantém uma documentação, um
    conjunto de exception handlers e um `dependency_overrides` só.
    """

    def __init__(
        self,
        app: ASGIApp,
        prefix: str,
        allow_methods: Sequence[str],
        allow_headers: Sequence[str],
        max_age: int = 600,
    ) -> None:
        """Guarda a aplicação e monta o CORS do Starlette para o prefixo informado."""
        self.app = app
        self.prefix = prefix.rstrip("/")
        self.cors = CORSMiddleware(
            app,
            allow_origins=["*"],
            allow_credentials=False,
            allow_methods=list(allow_methods),
            allow_headers=list(allow_headers),
            max_age=max_age,
        )

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Passa pelo CORS só as requisições HTTP cujo caminho está sob o prefixo."""
        path = scope.get("path", "")
        if scope["type"] == "http" and (path == self.prefix or path.startswith(f"{self.prefix}/")):
            await self.cors(scope, receive, send)
            return
        await self.app(scope, receive, send)
