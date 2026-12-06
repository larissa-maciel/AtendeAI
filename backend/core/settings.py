from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).parent.parent.parent

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]

MIN_SECRET_LENGTH = 32


class Settings(BaseSettings):
    """Configuração da aplicação, lida das variáveis de ambiente e do `.env` da raiz.

    Cada papel de LLM (assistente, validador, estruturação do cardápio e extrator do
    estudo do validador) tem o próprio modelo e herda `groq_model` quando ele não
    é definido. Assim dá para trocar só o assistente por um modelo maior sem
    mexer nos outros papéis. O extrator só é usado pelo estudo manual do validador.

    A chave de administração e o segredo das sessões do widget são obrigatórios:
    sem eles, a aplicação não sobe, em vez de subir com as rotas abertas. Os
    erros de validação não repetem o valor recebido, para um segredo inválido
    não aparecer no log da subida.
    """

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="allow",
        hide_input_in_errors=True,
    )

    groq_api_key: SecretStr = Field(
        validation_alias=AliasChoices("GROQ_API_KEY", "GROK_API_KEY")
    )
    admin_api_key: SecretStr = Field(validation_alias="ADMIN_API_KEY")
    widget_session_secret: SecretStr = Field(validation_alias="WIDGET_SESSION_SECRET")
    groq_model: str = "openai/gpt-oss-20b"
    assistant_model: str = ""
    validator_model: str = ""
    menu_structurer_model: str = ""
    extractor_model: str = ""
    llm_timeout_seconds: float = Field(default=60.0, gt=0)

    embedding_model: str = "intfloat/multilingual-e5-small"
    indexes_dir: Path = BASE_DIR / "backend" / "data" / "indexes"

    tesseract_lang: str = "por"
    tesseract_psm: int = Field(default=3, ge=0, le=13)

    menu_max_files: int = Field(default=10, ge=1)
    menu_max_file_mb: int = Field(default=10, ge=1)

    log_level: LogLevel = Field(default="INFO", validation_alias="LOG_LEVEL")

    @field_validator("log_level", mode="before")
    @classmethod
    def normalize_log_level(cls, value: object) -> object:
        """Aceita o nível em qualquer combinação de maiúsculas e minúsculas, como `warning`.

        O alias `LOG_LEVEL` faz o erro de um nível inválido citar o nome da
        variável de ambiente, e não o do campo.
        """
        return value.strip().upper() if isinstance(value, str) else value

    @field_validator("admin_api_key", "widget_session_secret")
    @classmethod
    def require_long_secret(cls, value: SecretStr) -> SecretStr:
        """Recusa segredos curtos, que seriam fáceis de adivinhar por tentativa.

        A chave de administração abre todas as rotas do restaurante, e o segredo
        das sessões assina a identidade de cada visitante do widget.
        """
        if len(value.get_secret_value()) < MIN_SECRET_LENGTH:
            raise ValueError(f"Deve ter pelo menos {MIN_SECRET_LENGTH} caracteres.")
        return value

    @model_validator(mode="after")
    def fill_role_models(self) -> "Settings":
        """Usa `groq_model` em cada papel de LLM que não tem modelo próprio."""
        self.assistant_model = self.assistant_model or self.groq_model
        self.validator_model = self.validator_model or self.groq_model
        self.menu_structurer_model = self.menu_structurer_model or self.groq_model
        self.extractor_model = self.extractor_model or self.groq_model
        return self

    @property
    def menu_max_file_bytes(self) -> int:
        """Tamanho máximo de cada imagem de cardápio, em bytes."""
        return self.menu_max_file_mb * 1024 * 1024


settings = Settings()
