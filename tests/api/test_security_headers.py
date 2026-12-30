from fastapi.testclient import TestClient

from apps.case_api.main import create_app


def test_security_headers_are_present() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/healthz")

    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["permissions-policy"] == "camera=(), microphone=(), geolocation=()"


def test_security_headers_are_present_on_unhandled_errors() -> None:
    app = create_app()

    @app.get("/test-unhandled-error")
    def unhandled_error() -> None:
        raise RuntimeError("secret implementation detail")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/test-unhandled-error")

    assert response.status_code == 500
    assert response.json()["error"] == {
        "code": "INTERNAL_SERVER_ERROR",
        "message": "Internal server error",
    }
    assert "secret implementation detail" not in response.text
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["permissions-policy"] == "camera=(), microphone=(), geolocation=()"
