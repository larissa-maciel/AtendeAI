import pytest
from pydantic import ValidationError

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


def test_log_level_defaults_to_info(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LOG_LEVEL", raising=False)

    assert build_settings(monkeypatch).log_level == "INFO"


def test_log_level_accepts_lowercase_names(monkeypatch: pytest.MonkeyPatch) -> None:
    assert build_settings(monkeypatch, LOG_LEVEL="warning").log_level == "WARNING"


def test_unknown_log_level_names_the_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(ValidationError) as error:
        build_settings(monkeypatch, LOG_LEVEL="VERBOSO")

    assert "LOG_LEVEL" in str(error.value)


@pytest.mark.parametrize("variable", ["ADMIN_API_KEY", "WIDGET_SESSION_SECRET"])
def test_missing_secret_names_the_variable(monkeypatch: pytest.MonkeyPatch, variable: str) -> None:
    monkeypatch.delenv(variable)

    with pytest.raises(ValidationError) as error:
        build_settings(monkeypatch)

    assert variable in str(error.value)


@pytest.mark.parametrize("variable", ["ADMIN_API_KEY", "WIDGET_SESSION_SECRET"])
def test_short_secret_is_refused_without_showing_it(monkeypatch: pytest.MonkeyPatch, variable: str) -> None:
    with pytest.raises(ValidationError) as error:
        build_settings(monkeypatch, **{variable: "curta-demai"})

    assert variable in str(error.value)
    assert "curta-demai" not in str(error.value)
