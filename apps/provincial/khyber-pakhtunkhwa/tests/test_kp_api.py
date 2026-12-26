from fastapi.testclient import TestClient
from app.kp_main import app

def test_kp_directory_is_synthetic_and_seeded():
    with TestClient(app) as client:
        response = client.get("/api/v1/kp/districts")
        assert response.status_code == 200
        records = response.json()
        assert len(records) == 5
        assert all(row["data_classification"] == "SYNTHETIC" for row in records)
        assert any(row["district_code"] == "KP-SYN-PES" for row in records)

def test_kp_directory_filters_by_division():
    with TestClient(app) as client:
        response = client.get("/api/v1/kp/districts", params={"division": "Peshawar"})
        assert response.status_code == 200
        assert len(response.json()) == 1

def test_unknown_kp_district_returns_404():
    with TestClient(app) as client:
        assert client.get("/api/v1/kp/districts/UNKNOWN").status_code == 404

def test_kp_openapi_descriptor():
    with TestClient(app) as client:
        spec = client.get("/xroad/openapi.json").json()
        assert spec["openapi"].startswith("3.")
        assert spec["servers"][0]["url"] == "http://pakgov-synthetic-kp:8000"
        assert "/api/v1/kp/districts" in spec["paths"]
