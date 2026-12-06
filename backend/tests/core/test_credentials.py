from core.credentials import new_widget_key, new_widget_secret


def test_widget_key_is_public_and_random() -> None:
    first, second = new_widget_key(), new_widget_key()

    assert first.startswith("rk_pub_")
    assert first != second
    assert len(first) <= 64


def test_widget_secret_is_marked_as_secret_and_random() -> None:
    first, second = new_widget_secret(), new_widget_secret()

    assert first.startswith("rk_sec_")
    assert first != second
    assert len(first) <= 64
