from fastapi.testclient import TestClient

from db_auto_router.webui.security import create_app


def test_api_requires_token():
    app = create_app(token="test-token")

    @app.get("/api/health")
    def health():
        return {"ok": True}

    client = TestClient(app)
    assert client.get("/api/health").status_code == 401
    assert client.get("/api/health", headers={"X-Auth-Token": "test-token"}).status_code == 200


def test_api_rejects_untrusted_host():
    app = create_app(token="test-token")

    @app.get("/api/health")
    def health():
        return {"ok": True}

    client = TestClient(app)
    response = client.get(
        "/api/health",
        headers={"X-Auth-Token": "test-token", "Host": "evil.example"},
    )
    assert response.status_code == 403


def test_api_rejects_untrusted_origin():
    app = create_app(token="test-token")

    @app.get("/api/health")
    def health():
        return {"ok": True}

    client = TestClient(app)
    response = client.get(
        "/api/health",
        headers={"X-Auth-Token": "test-token", "Origin": "https://evil.example"},
    )
    assert response.status_code == 403


def test_api_rejects_large_request_body():
    app = create_app(token="test-token")

    @app.post("/api/echo")
    def echo(payload: dict):
        return payload

    client = TestClient(app)
    response = client.post(
        "/api/echo",
        headers={"X-Auth-Token": "test-token", "Content-Length": str(2 * 1024 * 1024)},
        json={"value": "x"},
    )
    assert response.status_code == 413
