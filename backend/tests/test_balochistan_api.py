from fastapi.testclient import TestClient

from app.balochistan_main import app


def test_balochistan_directory_is_synthetic_and_seeded():
    with TestClient(app) as client:
        response = client.get("/api/v1/balochistan/districts")
        assert response.status_code == 200
        records = response.json()
        assert len(records) == 5
        assert all(row["data_classification"] == "SYNTHETIC" for row in records)
        assert any(row["district_code"] == "BA-SYN-QTA" for row in records)


def test_balochistan_directory_filters_by_division():
    with TestClient(app) as client:
        response = client.get(
            "/api/v1/balochistan/districts", params={"division": "Makran"}
        )
        assert response.status_code == 200
        assert len(response.json()) == 2


def test_unknown_balochistan_district_returns_404():
    with TestClient(app) as client:
        assert client.get(
            "/api/v1/balochistan/districts/UNKNOWN"
        ).status_code == 404


def test_balochistan_openapi_descriptor():
    with TestClient(app) as client:
        spec = client.get("/xroad/openapi.json").json()
        assert spec["openapi"].startswith("3.")
        assert spec["servers"][0]["url"] == "http://pakgov-synthetic-balochistan:8000"
        assert "/api/v1/balochistan/districts" in spec["paths"]
