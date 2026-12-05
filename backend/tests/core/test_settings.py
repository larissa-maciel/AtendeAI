import pytest

from core.settings import Settings

ROLE_VARIABLES = ("ASSISTANT_MODEL", "VALIDATOR_MODEL", "MENU_STRUCTURER_MODEL", "EXTRACTOR_MODEL", "GROQ_MODEL")


def build_settings(monkeypatch: pytest.MonkeyPatch, **variables: str) -> Settings:
    """Cria a configuração só com as variáveis informadas, sem ler o `.env` real."""
    for name in ROLE_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "chave-de-teste")
    for name, value in variables.items():
        monkeypatch.setenv(name, value)
    return Settings(_env_file=None)


def test_every_role_inherits_the_default_model(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = build_settings(monkeypatch, GROQ_MODEL="modelo-base")

    assert settings.assistant_model == "modelo-base"
    assert settings.validator_model == "modelo-base"
    assert settings.menu_structurer_model == "modelo-base"
    assert settings.extractor_model == "modelo-base"


def test_extractor_model_can_differ_from_the_other_roles(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = build_settings(monkeypatch, GROQ_MODEL="modelo-base", EXTRACTOR_MODEL="modelo-maior")

    assert settings.extractor_model == "modelo-maior"
    assert settings.validator_model == "modelo-base"
    assert settings.assistant_model == "modelo-base"
