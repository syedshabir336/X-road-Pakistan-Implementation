import json

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("NADRA_CENTRE_API_KEYS", json.dumps({
        "test-admin-key": {"staff_id": "ADMIN-TEST", "centre_id": "CENTRE-TEST", "roles": ["NADRA_ADMIN"]},
    }))
    with TestClient(app) as test_client:
        yield test_client


def test_health_is_marked_synthetic(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["data_classification"] == "SYNTHETIC"


def test_readiness_checks_database(client):
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json()["database"] == "reachable"


def test_seeded_citizen_lookup(client):
    response = client.get("/api/v1/citizens/PK-SYN-000001", headers={"Authorization": "Bearer test-admin-key"})
    assert response.status_code == 200
    assert response.json()["full_name"] == "Ayesha Noor"
    assert response.json()["data_classification"] == "SYNTHETIC"


def test_identity_verify_only_matches_demo_identifier(client):
    response = client.post("/api/v1/identity/verify", json={"cnic": "00000-0000000-0"})
    assert response.status_code == 200
    assert response.json()["verified"] is True
    assert response.json()["citizen_id"] == "PK-SYN-000001"


def test_unknown_identifier_does_not_verify(client):
    response = client.post("/api/v1/identity/verify", json={"cnic": "12345-1234567-1"})
    assert response.status_code == 200
    assert response.json()["verified"] is False


def test_xroad_openapi_description_exposes_only_identity_verification(client):
    response = client.get("/xroad/openapi.json")
    assert response.status_code == 200
    spec = response.json()
    assert spec["openapi"].startswith("3.")
    assert spec["servers"][0]["url"] == "http://pakgov-synthetic-nadra:8000"
    assert "/api/v1/identity/verify" in spec["paths"]


def test_portal_serves_citizen_and_staff_workspace_assets(client):
    home = client.get("/")
    assert home.status_code == 200
    assert "Pakistan Digital Services" in home.text
    assert "SYNTHETIC DEMO" in home.text
    stylesheet = client.get("/portal/styles.css")
    script = client.get("/portal/app.js")
    assert stylesheet.status_code == 200
    assert "auth-layout" in stylesheet.text
    assert script.status_code == 200
    assert "/api/v1/centres/family-relationship-requests" in script.text
