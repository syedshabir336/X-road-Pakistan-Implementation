import hashlib
import json
import os
import sys
import tempfile
from datetime import timezone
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
from app.main import AgencyRecord, AuditEvent, DisclosureGrant, SessionLocal, app, startup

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



def test_disclosure_is_audited_with_digest_link():
    with SessionLocal() as db:
        events = db.query(AuditEvent).order_by(AuditEvent.sequence).all()
        assert events
        previous = "GENESIS"
        for event in events:
            assert event.previous_digest == previous
            payload = {
                "event_id": event.event_id,
                "actor": event.actor,
                "consumer_agency": event.consumer_agency,
                "action": event.action,
                "record_ref": event.record_ref,
                "purpose": event.purpose,
                "legal_authority_ref": event.legal_authority_ref,
                "agency_case_ref": event.agency_case_ref,
                "field_scope": json.loads(event.field_scope),
                "occurred_at": (event.occurred_at.replace(tzinfo=timezone.utc) if event.occurred_at.tzinfo is None else event.occurred_at).isoformat(),
                "previous_digest": event.previous_digest,
            }
            expected = hashlib.sha256(
                json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest()
            assert event.digest == expected
            previous = event.digest


def test_missing_demo_officer_is_denied():
    response = client.post(
        "/api/v1/records/FIA-SYN-0001/disclosure",
        headers={
            "X-Road-Client": "NCCIA-TEST-SUBSYSTEM",
            "X-Road-Purpose": "RELATED_INVESTIGATION",
        },
        json={
            "agency_case_ref": "NCCIA-CASE-SYN-001",
            "legal_authority_ref": "SYNTHETIC-AUTHORITY-001",
            "purpose": "RELATED_INVESTIGATION",
            "requested_fields": ["record_ref"],
        },
    )
    assert response.status_code == 401


def test_unregistered_consumer_is_denied():
    response = client.post(
        "/api/v1/records/FIA-SYN-0001/disclosure",
        headers={
            "X-Road-Client": "UNKNOWN-SUBSYSTEM",
            "X-Road-Purpose": "RELATED_INVESTIGATION",
            "X-Demo-Actor": "synthetic-authorised-officer",
        },
        json={
            "agency_case_ref": "NCCIA-CASE-SYN-001",
            "legal_authority_ref": "SYNTHETIC-AUTHORITY-001",
            "purpose": "RELATED_INVESTIGATION",
            "requested_fields": ["record_ref"],
        },
    )
    assert response.status_code == 403



def test_inactive_source_grant_is_denied():
    with SessionLocal() as db:
        grant = db.query(DisclosureGrant).filter_by(record_ref="FIA-SYN-0001").one()
        grant.active = False
        db.commit()
    try:
        response = client.post(
            "/api/v1/records/FIA-SYN-0001/disclosure",
            headers={
                "X-Road-Client": "NCCIA-TEST-SUBSYSTEM",
                "X-Road-Purpose": "RELATED_INVESTIGATION",
                "X-Demo-Actor": "synthetic-authorised-officer",
            },
            json={
                "agency_case_ref": "NCCIA-CASE-SYN-002",
                "legal_authority_ref": "SYNTHETIC-AUTHORITY-002",
                "purpose": "RELATED_INVESTIGATION",
                "requested_fields": ["record_ref"],
            },
        )
        assert response.status_code == 403
    finally:
        with SessionLocal() as db:
            grant = db.query(DisclosureGrant).filter_by(record_ref="FIA-SYN-0001").one()
            grant.active = True
            db.commit()


def test_non_synthetic_record_is_never_disclosed():
    with SessionLocal() as db:
        record = db.get(AgencyRecord, "FIA-SYN-0001")
        record.classification = "RESTRICTED"
        db.commit()
    try:
        response = client.post(
            "/api/v1/records/FIA-SYN-0001/disclosure",
            headers={
                "X-Road-Client": "NCCIA-TEST-SUBSYSTEM",
                "X-Road-Purpose": "RELATED_INVESTIGATION",
                "X-Demo-Actor": "synthetic-authorised-officer",
            },
            json={
                "agency_case_ref": "NCCIA-CASE-SYN-003",
                "legal_authority_ref": "SYNTHETIC-AUTHORITY-003",
                "purpose": "RELATED_INVESTIGATION",
                "requested_fields": ["record_ref"],
            },
        )
        assert response.status_code == 404
    finally:
        with SessionLocal() as db:
            record = db.get(AgencyRecord, "FIA-SYN-0001")
            record.classification = "SYNTHETIC"
            db.commit()


def test_demo_officer_agency_must_match_xroad_consumer(monkeypatch):
    import app.main as provider

    monkeypatch.setattr(provider, "DEMO_CONSUMER_AGENCY", "FIA")
    response = client.post(
        "/api/v1/records/FIA-SYN-0001/disclosure",
        headers={
            "X-Road-Client": "NCCIA-TEST-SUBSYSTEM",
            "X-Road-Purpose": "RELATED_INVESTIGATION",
            "X-Demo-Actor": "synthetic-authorised-officer",
        },
        json={
            "agency_case_ref": "NCCIA-CASE-SYN-004",
            "legal_authority_ref": "SYNTHETIC-AUTHORITY-004",
            "purpose": "RELATED_INVESTIGATION",
            "requested_fields": ["record_ref"],
        },
    )
    assert response.status_code == 403
