from fastapi.testclient import TestClient
from app.punjab_main import app

def test_punjab_directory_is_synthetic_and_seeded():
    with TestClient(app) as client:
        response = client.get("/api/v1/punjab/districts")
        assert response.status_code == 200
        records = response.json()
        assert len(records) == 5
        assert all(row["data_classification"] == "SYNTHETIC" for row in records)
        assert any(row["district_code"] == "PB-SYN-LHR" for row in records)

def test_punjab_directory_filters_by_division():
    with TestClient(app) as client:
        response = client.get("/api/v1/punjab/districts", params={"division": "Lahore"})
        assert response.status_code == 200
        assert len(response.json()) == 1

def test_unknown_punjab_district_returns_404():
    with TestClient(app) as client:
        assert client.get("/api/v1/punjab/districts/UNKNOWN").status_code == 404

def test_punjab_openapi_descriptor():
    with TestClient(app) as client:
        spec = client.get("/xroad/openapi.json").json()
        assert spec["openapi"].startswith("3.")
        assert spec["servers"][0]["url"] == "http://pakgov-synthetic-punjab:8000"
        assert "/api/v1/punjab/districts" in spec["paths"]
