from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_is_marked_synthetic():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["data_classification"] == "SYNTHETIC"


def test_seeded_citizen_lookup():
    response = client.get("/api/v1/citizens/PK-SYN-000001")
    assert response.status_code == 200
    assert response.json()["full_name"] == "Ayesha Noor"
    assert response.json()["data_classification"] == "SYNTHETIC"


def test_identity_verify_only_matches_demo_identifier():
    response = client.post("/api/v1/identity/verify", json={"cnic": "00000-0000000-0"})
    assert response.status_code == 200
    assert response.json()["verified"] is True
    assert response.json()["citizen_id"] == "PK-SYN-000001"


def test_unknown_identifier_does_not_verify():
    response = client.post("/api/v1/identity/verify", json={"cnic": "12345-1234567-1"})
    assert response.status_code == 200
    assert response.json()["verified"] is False

def test_xroad_openapi_description_exposes_only_identity_verification():
    response = client.get("/xroad/openapi.json")
    assert response.status_code == 200
    spec = response.json()
    assert spec["openapi"].startswith("3.")
    assert spec["servers"][0]["url"] == "http://pakgov-synthetic-nadra:8000"
    assert "/api/v1/identity/verify" in spec["paths"]
