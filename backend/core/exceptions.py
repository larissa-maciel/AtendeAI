class AppError(Exception):
    """Erro esperado da aplicação, que vira uma resposta HTTP com mensagem em português."""

    status_code: int = 400

    def __init__(self, message: str) -> None:
        """Guarda a mensagem que será devolvida ao cliente da API."""
        super().__init__(message)
        self.message = message


class NotFoundError(AppError):
    """Recurso inexistente, ou que pertence a outro restaurante."""

    status_code = 404


class ConflictError(AppError):
    """Recurso que já existe e não pode ser criado de novo."""

    status_code = 409
