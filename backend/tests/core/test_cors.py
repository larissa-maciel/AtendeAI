from fastapi.testclient import TestClient

SITE = "http://localhost:8030"
PREFLIGHT = {
    "Origin": SITE,
    "Access-Control-Request-Method": "POST",
    "Access-Control-Request-Headers": "authorization,content-type",
}


def test_widget_preflight_allows_the_page_to_call_the_api(anonymous_client: TestClient) -> None:
    response = anonymous_client.options("/widget/messages", headers=PREFLIGHT)

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "*"
    assert "POST" in response.headers["access-control-allow-methods"]
    assert "authorization" in response.headers["access-control-allow-headers"].lower()
    assert "access-control-allow-credentials" not in response.headers


def test_widget_error_answers_can_be_read_by_the_page(anonymous_client: TestClient) -> None:
    response = anonymous_client.post(
        "/widget/sessions", json={"restaurant_key": "rk_pub_nao-existe"}, headers={"Origin": SITE}
    )

    assert response.status_code == 401
    assert response.headers["access-control-allow-origin"] == "*"


def test_restaurant_routes_never_allow_other_pages(anonymous_client: TestClient) -> None:
    preflight = anonymous_client.options("/restaurants", headers=PREFLIGHT)
    request = anonymous_client.post("/restaurants", json={"name": "Cantina"}, headers={"Origin": SITE})

    assert "access-control-allow-origin" not in preflight.headers
    assert "access-control-allow-origin" not in request.headers


def test_paths_that_only_start_like_the_prefix_are_not_released(anonymous_client: TestClient) -> None:
    response = anonymous_client.options("/widgetx", headers=PREFLIGHT)

    assert "access-control-allow-origin" not in response.headers
