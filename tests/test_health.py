from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok" and body["provider"] and body["model"]
    assert set(body) == {"status", "provider", "model"}          # nothing else, and no keys or URLs
