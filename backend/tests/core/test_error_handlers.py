from core.error_handlers import translate_validation_error


def test_translates_known_error_type_with_context() -> None:
    """Tipos conhecidos viram mensagem em português, com os limites do contexto."""
    error = {"type": "string_too_long", "msg": "String should have at most 5 characters", "ctx": {"max_length": 5}}

    assert translate_validation_error(error) == "Deve ter no máximo 5 caracteres."


def test_value_error_keeps_project_message_without_prefix() -> None:
    """Mensagens dos validadores do projeto chegam sem o prefixo do Pydantic."""
    error = {"type": "value_error", "msg": "Value error, Informe algo.", "ctx": {"error": ValueError("Informe algo.")}}

    assert translate_validation_error(error) == "Informe algo."


def test_unknown_error_type_keeps_original_message() -> None:
    """Tipo sem tradução mantém a mensagem original."""
    error = {"type": "something_new", "msg": "Original message"}

    assert translate_validation_error(error) == "Original message"
