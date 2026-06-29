from fastapi.testclient import TestClient

from bank_analyzer_backend.main import app


def test_health_endpoint() -> None:
    response = TestClient(app).get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "database": "configured",
        "service": "bank-statement-analyzer",
        "status": "ok",
    }


def test_openapi_schema_is_available() -> None:
    response = TestClient(app).get("/openapi.json")

    assert response.status_code == 200
    assert response.json()["info"]["title"] == "Bank Statement Analyzer API"
