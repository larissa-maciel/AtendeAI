from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).parent.parent.parent

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class Settings(BaseSettings):
    """Configuração da aplicação, lida das variáveis de ambiente e do `.env` da raiz.

    Cada papel de LLM (assistente, validador, estruturação do cardápio e extrator do
    estudo do validador) tem o próprio modelo e herda `groq_model` quando ele não
    é definido. Assim dá para trocar só o assistente por um modelo maior sem
    mexer nos outros papéis. O extrator só é usado pelo estudo manual do validador.
    """

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="allow",
    )

    groq_api_key: SecretStr = Field(
        validation_alias=AliasChoices("GROQ_API_KEY", "GROK_API_KEY")
    )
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
