from typing import Any

from fastapi import FastAPI

BINARY_MEDIA_TYPE = "application/octet-stream"


def use_binary_format_for_files(node: Any) -> None:
    """Troca, no contrato OpenAPI, a descrição de arquivo do OpenAPI 3.1 pela do 3.0.

    O FastAPI descreve um arquivo enviado como `contentMediaType:
    application/octet-stream`, mas o Swagger UI só desenha o seletor de arquivo
    para `format: binary`: com a forma do 3.1, sobretudo dentro de uma lista, a
    página mostra caixas de texto e não dá para escolher a foto. A troca é feita
    no próprio dicionário e pode ser repetida sem efeito.
    """
    if isinstance(node, dict):
        if node.get("type") == "string" and node.get("contentMediaType") == BINARY_MEDIA_TYPE:
            del node["contentMediaType"]
            node["format"] = "binary"
        for child in node.values():
            use_binary_format_for_files(child)
    elif isinstance(node, list):
        for child in node:
            use_binary_format_for_files(child)


def install_openapi_file_format(app: FastAPI) -> None:
    """Faz o contrato publicado por `app` descrever arquivos como `format: binary`."""
    generate = app.openapi

    def openapi() -> dict[str, Any]:
        """Devolve o contrato gerado pelo FastAPI já com os arquivos corrigidos."""
        schema = generate()
        use_binary_format_for_files(schema)
        return schema

    app.openapi = openapi
