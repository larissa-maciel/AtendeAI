from pathlib import Path

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).parent.parent.parent


class Settings(BaseSettings):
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


settings = Settings()
