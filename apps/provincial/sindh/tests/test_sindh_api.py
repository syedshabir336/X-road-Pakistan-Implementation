from fastapi.testclient import TestClient

from app.sindh_main import app


def test_sindh_directory_is_synthetic_and_seeded():
    with TestClient(app) as client:
        response = client.get("/api/v1/sindh/districts")
        assert response.status_code == 200
        records = response.json()
        assert len(records) == 5
        assert all(row["data_classification"] == "SYNTHETIC" for row in records)
        assert any(row["district_code"] == "SD-SYN-KHI-CENTRAL" for row in records)


def test_sindh_directory_can_filter_by_division():
    with TestClient(app) as client:
        response = client.get("/api/v1/sindh/districts", params={"division": "Karachi"})
        assert response.status_code == 200
        assert len(response.json()) == 2


def test_sindh_unknown_district_returns_404():
    with TestClient(app) as client:
        response = client.get("/api/v1/sindh/districts/NOT-A-REAL-DISTRICT")
        assert response.status_code == 404


def test_sindh_xroad_openapi_has_only_directory_operations():
    with TestClient(app) as client:
        response = client.get("/xroad/openapi.json")
        assert response.status_code == 200
        spec = response.json()
        assert spec["openapi"].startswith("3.")
        assert spec["servers"][0]["url"] == "http://pakgov-synthetic-sindh:8000"
        assert "/api/v1/sindh/districts" in spec["paths"]
