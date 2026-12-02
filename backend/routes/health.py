from fastapi import APIRouter

from schemas import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Informa que a API está de pé.

    Não consulta o banco nem o modelo de propósito: o `lifespan` só libera a
    API depois de prepará-los, então qualquer resposta já prova que estão
    prontos, e a sonda do container não gasta recursos a cada verificação.
    """
    return HealthResponse(status="ok")
