from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from core.exceptions import AppError

VALIDATION_MESSAGES: dict[str, str] = {
    "missing": "Campo obrigatório.",
    "string_type": "Deve ser um texto.",
    "string_too_short": "Deve ter pelo menos {min_length} caractere(s).",
    "string_too_long": "Deve ter no máximo {max_length} caracteres.",
    "list_type": "Deve ser uma lista.",
    "too_short": "Deve ter pelo menos {min_length} item(ns).",
    "too_long": "Deve ter no máximo {max_length} itens.",
    "int_type": "Deve ser um número inteiro.",
    "int_parsing": "Deve ser um número inteiro.",
    "greater_than_equal": "Deve ser maior ou igual a {ge}.",
    "less_than_equal": "Deve ser menor ou igual a {le}.",
    "json_invalid": "JSON inválido.",
    "model_attributes_type": "Formato inválido.",
    "dict_type": "Formato inválido.",
}


def translate_validation_error(error: dict[str, Any]) -> str:
    """Traduz para português a mensagem de um erro de validação do Pydantic.

    Erros levantados pelos validadores do projeto já vêm em português e só
    perdem o prefixo "Value error" que o Pydantic adiciona. Tipos de erro sem
    tradução mantêm a mensagem original.
    """
    error_type = error.get("type", "")
    context = error.get("ctx") or {}
    if error_type == "value_error" and "error" in context:
        return str(context["error"])
    template = VALIDATION_MESSAGES.get(error_type)
    if template is None:
        return str(error.get("msg", ""))
    try:
        return template.format(**context)
    except (KeyError, IndexError):
        return str(error.get("msg", ""))


async def handle_app_error(_: Request, error: AppError) -> JSONResponse:
    """Devolve o status e a mensagem do erro esperado da aplicação."""
    return JSONResponse(status_code=error.status_code, content={"detail": error.message})


async def handle_validation_error(_: Request, error: RequestValidationError) -> JSONResponse:
    """Devolve `422` no formato padrão do FastAPI, com as mensagens em português."""
    details = [
        {
            "loc": list(item.get("loc", ())),
            "msg": translate_validation_error(item),
            "type": item.get("type", ""),
        }
        for item in error.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(details)})


def register_error_handlers(app: FastAPI) -> None:
    """Liga os handlers de erro da aplicação ao FastAPI."""
    app.add_exception_handler(AppError, handle_app_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
