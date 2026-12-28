import os
import sys
import tempfile
from pathlib import Path

# Configure isolated synthetic service before importing the application.
_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp.close()
os.environ["LAW_ENFORCEMENT_AGENCY"] = "FIA"
os.environ["LAW_ENFORCEMENT_PROFILE"] = "fia"
os.environ["LAW_ENFORCEMENT_DATABASE_URL"] = f"sqlite:///{_tmp.name}"
os.environ["LAW_ENFORCEMENT_ALLOW_SYNTHETIC_DEMO"] = "true"
os.environ["LAW_ENFORCEMENT_XROAD_CLIENT_AGENCY_MAP"] = '{"NCCIA-TEST-SUBSYSTEM":"NCCIA"}'

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient
from app.main import app, startup

# TestClient does not run ASGI lifespan unless used as a context manager.
# Initialise the isolated test database explicitly so tests can share one client.
startup()
client = TestClient(app)


def test_health_and_openapi():
    assert client.get("/health").json()["agency"] == "FIA"
    assert client.get("/xroad/openapi.json").status_code == 200


def test_exact_reference_requires_transport_and_officer():
    headers = {
        "X-Road-Client": "NCCIA-TEST-SUBSYSTEM",
        "X-Road-Purpose": "RELATED_INVESTIGATION",
        "X-Demo-Actor": "synthetic-authorised-officer",
    }
    response = client.post(
        "/api/v1/records/FIA-SYN-0001/disclosure",
        headers=headers,
        json={
            "agency_case_ref": "NCCIA-CASE-SYN-001",
            "legal_authority_ref": "SYNTHETIC-AUTHORITY-001",
            "purpose": "RELATED_INVESTIGATION",
            "requested_fields": ["record_ref", "record_type", "status"],
        },
    )
    assert response.status_code == 200
    assert response.json()["data_classification"] == "SYNTHETIC"
    assert response.json()["record"]["record_ref"] == "FIA-SYN-0001"


def test_no_person_search_endpoint():
    assert client.get("/api/v1/records?name=someone").status_code == 404


def test_field_escalation_is_denied():
    headers = {
        "X-Road-Client": "NCCIA-TEST-SUBSYSTEM",
        "X-Road-Purpose": "RELATED_INVESTIGATION",
        "X-Demo-Actor": "synthetic-authorised-officer",
    }
    response = client.post(
        "/api/v1/records/FIA-SYN-0001/disclosure",
        headers=headers,
        json={
            "agency_case_ref": "NCCIA-CASE-SYN-001",
            "legal_authority_ref": "SYNTHETIC-AUTHORITY-001",
            "purpose": "RELATED_INVESTIGATION",
            "requested_fields": ["record_ref", "national_id"],
        },
    )
    assert response.status_code == 422


def test_transport_purpose_must_match_body():
    headers = {
        "X-Road-Client": "NCCIA-TEST-SUBSYSTEM",
        "X-Road-Purpose": "COURT_ORDER_COMPLIANCE",
        "X-Demo-Actor": "synthetic-authorised-officer",
    }
    response = client.post(
        "/api/v1/records/FIA-SYN-0001/disclosure",
        headers=headers,
        json={
            "agency_case_ref": "NCCIA-CASE-SYN-001",
            "legal_authority_ref": "SYNTHETIC-AUTHORITY-001",
            "purpose": "RELATED_INVESTIGATION",
            "requested_fields": ["record_ref"],
        },
    )
    assert response.status_code == 403
