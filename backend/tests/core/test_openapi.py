from fastapi.testclient import TestClient

from core.openapi import use_binary_format_for_files


def test_octet_stream_string_becomes_binary_format() -> None:
    """Um arquivo descrito à moda do OpenAPI 3.1 passa a usar `format: binary`, inclusive dentro de listas."""
    schema = {
        "properties": {
            "photo": {"type": "string", "contentMediaType": "application/octet-stream"},
            "images": {
                "type": "array",
                "items": {"type": "string", "contentMediaType": "application/octet-stream"},
            },
        }
    }

    use_binary_format_for_files(schema)

    assert schema["properties"]["photo"] == {"type": "string", "format": "binary"}
    assert schema["properties"]["images"]["items"] == {"type": "string", "format": "binary"}


def test_other_strings_are_left_untouched() -> None:
    """Texto comum e outros tipos de conteúdo não são alterados."""
    schema = {
        "name": {"type": "string", "contentMediaType": "text/plain"},
        "title": {"type": "string"},
    }
    expected = {
        "name": {"type": "string", "contentMediaType": "text/plain"},
        "title": {"type": "string"},
    }

    use_binary_format_for_files(schema)

    assert schema == expected


def test_conversion_can_be_repeated() -> None:
    """Aplicar a troca duas vezes dá o mesmo resultado que aplicar uma."""
    schema = {"file": {"type": "string", "contentMediaType": "application/octet-stream"}}

    use_binary_format_for_files(schema)
    use_binary_format_for_files(schema)

    assert schema == {"file": {"type": "string", "format": "binary"}}


def test_published_contract_describes_menu_images_as_binary(client: TestClient) -> None:
    """O contrato publicado pela API descreve as fotos do cardápio como arquivos binários."""
    schemas = client.get("/openapi.json").json()["components"]["schemas"]

    images = next(
        schema["properties"]["images"]
        for name, schema in schemas.items()
        if name.startswith("Body_upload_menu")
    )

    assert images["items"] == {"type": "string", "format": "binary"}
