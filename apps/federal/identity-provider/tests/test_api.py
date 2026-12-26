import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    # Entering TestClient as a context manager runs FastAPI lifespan hooks,
    # which create the schema and seed the synthetic demonstration records.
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


def test_xroad_status_does_not_expose_configuration(client, monkeypatch):
    monkeypatch.setenv("XROAD_CLIENT_ID", "TEST/GOV/DEMO/CONSUMER")
    monkeypatch.setenv("XROAD_NADRA_VERIFY_URL", "http://security-server.invalid/r1/demo")
    response = client.get("/api/v1/federal/xroad/status")
    assert response.status_code == 200
    assert response.json()["configured"] is True
    assert "security-server.invalid" not in response.text
    assert "TEST/GOV/DEMO/CONSUMER" not in response.text


def test_federal_route_fails_closed_when_xroad_is_not_configured(client, monkeypatch):
    monkeypatch.delenv("XROAD_CLIENT_ID", raising=False)
    monkeypatch.delenv("XROAD_NADRA_VERIFY_URL", raising=False)
    response = client.post(
        "/api/v1/federal/identity/verify",
        json={"cnic": "00000-0000000-0"},
    )
    assert response.status_code == 503


def test_seeded_citizen_lookup(client):
    response = client.get("/api/v1/citizens/PK-SYN-000001")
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


def test_federal_balochistan_directory_route_fails_closed_when_unconfigured(client, monkeypatch):
    monkeypatch.delenv("XROAD_CLIENT_ID", raising=False)
    monkeypatch.delenv("XROAD_BALOCHISTAN_OFFICES_URL", raising=False)
    response = client.get("/api/v1/federal/balochistan/local-government-offices")
    assert response.status_code == 503


def test_federal_balochistan_directory_route_uses_xroad_client(client, monkeypatch):
    from app import main

    seen = {}
    def fake_directory(office_type=None, district_code=None):
        seen["filters"] = (office_type, district_code)
        return [{"office_code": "LG-DEMO-QTA", "data_classification": "SYNTHETIC"}]

    monkeypatch.setattr(main, "list_balochistan_offices_via_xroad", fake_directory)
    response = client.get(
        "/api/v1/federal/balochistan/local-government-offices",
        params={"office_type": "MUNICIPAL_CORPORATION", "district_code": "BA-SYN-QTA"},
    )
    assert response.status_code == 200
    assert response.json()[0]["office_code"] == "LG-DEMO-QTA"
    assert seen["filters"] == ("MUNICIPAL_CORPORATION", "BA-SYN-QTA")


def test_balochistan_xroad_status_does_not_expose_configuration(client, monkeypatch):
    monkeypatch.setenv("XROAD_CLIENT_ID", "TEST/GOV/PK-DEMO-FEDERAL/IDENTITY-PORTAL")
    monkeypatch.setenv("XROAD_BALOCHISTAN_OFFICES_URL", "http://security-server.invalid/r1/demo")
    response = client.get("/api/v1/federal/balochistan/xroad/status")
    assert response.status_code == 200
    assert response.json()["configured"] is True
    assert "security-server.invalid" not in response.text
    assert "TEST/GOV/PK-DEMO-FEDERAL/IDENTITY-PORTAL" not in response.text
