class AppError(Exception):
    """Erro esperado da aplicação, que vira uma resposta HTTP com mensagem em português."""

    status_code: int = 400

    def __init__(self, message: str) -> None:
        """Guarda a mensagem que será devolvida ao cliente da API."""
        super().__init__(message)
        self.message = message


class UnauthorizedError(AppError):
    """A requisição não traz uma credencial válida: chave, token ou sessão ausente, errada ou expirada."""

    status_code = 401


class ForbiddenError(AppError):
    """A credencial é válida, mas não permite esta operação ou esta origem."""

    status_code = 403


class NotFoundError(AppError):
    """Recurso inexistente, ou que pertence a outro restaurante."""

    status_code = 404


class ConflictError(AppError):
    """Recurso que já existe e não pode ser criado de novo."""

    status_code = 409


class LLMUnavailableError(AppError):
    """O provedor de LLM falhou ou não respondeu a tempo."""

    status_code = 503


class UnreadableMenuError(AppError):
    """O cardápio enviado não pôde ser lido: imagem ilegível ou sem nenhum prato."""

    status_code = 422


class MenuProcessingError(AppError):
    """Falha interna ao processar o cardápio, depois de os arquivos serem aceitos."""

    status_code = 500


class InvalidUploadError(AppError):
    """O envio de arquivos não cumpre as regras de quantidade."""

    status_code = 422


class UnsupportedMediaTypeError(AppError):
    """O arquivo enviado não é de um tipo aceito."""

    status_code = 415


class PayloadTooLargeError(AppError):
    """O arquivo ou o envio inteiro passa do tamanho máximo."""

    status_code = 413
