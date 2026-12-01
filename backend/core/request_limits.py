from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse

from core.settings import settings

MULTIPART_OVERHEAD_BYTES = 1024 * 1024


def is_menu_upload(request: Request) -> bool:
    """Indica se a requisição é um envio de cardápio."""
    return request.method == "POST" and request.url.path.endswith("/menu")


async def limit_menu_upload_size(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Recusa com `413` o envio de cardápio cujo corpo declarado passa do máximo possível.

    O Starlette grava os arquivos em disco antes de a rota rodar, então o
    limite por arquivo da rota chegaria tarde para um corpo gigante. Esta
    checagem usa o `Content-Length` e barra o envio logo na entrada. Um corpo
    sem `Content-Length` (chunked) não é barrado aqui e cai no limite por
    arquivo da rota.
    """
    if is_menu_upload(request):
        declared = request.headers.get("content-length")
        maximum = settings.menu_max_files * settings.menu_max_file_bytes + MULTIPART_OVERHEAD_BYTES
        if declared is not None and declared.isdigit() and int(declared) > maximum:
            return JSONResponse(
                status_code=413,
                content={"detail": "O envio é grande demais para um cardápio."},
            )
    return await call_next(request)
