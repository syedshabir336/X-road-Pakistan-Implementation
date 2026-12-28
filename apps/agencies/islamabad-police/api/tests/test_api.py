import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import current_principal
from app.main import app, get_db
from app.models import Base, ComplaintIdempotency

@pytest.fixture()
def client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(engine)
    def override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()
    principal = {"subject": "citizen-1", "roles": ["CITIZEN"], "org_units": [], "agency": "ISLAMABAD_POLICE", "agency_intake": False}
    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_principal] = lambda: principal
    with TestClient(app) as test_client:
        test_client.principal = principal
        test_client.session_factory = TestingSession
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()

def test_citizen_can_only_list_own_complaints(client):
    response = client.post("/api/v1/citizen/complaints", json={
        "category": "GENERAL", "description": "Synthetic test complaint description"
    })
    assert response.status_code == 201
    complaint_id = response.json()["complaint_id"]
    assert client.get("/api/v1/citizen/complaints").json()[0]["complaint_id"] == complaint_id
    client.principal.update(subject="citizen-2")
    assert client.get("/api/v1/citizen/complaints").json() == []

def test_staff_queue_rejects_unit_outside_signed_scope(client):
    client.principal.update(subject="officer-1", roles=["OFFICER"], org_units=["G-10"])
    assert client.get("/api/v1/staff/complaints?unit=F-6").status_code == 403

def test_assignment_and_status_are_scoped_and_audited(client):
    created = client.post("/api/v1/citizen/complaints", json={
        "category": "GENERAL", "description": "Synthetic test complaint description"
    }).json()
    client.principal.update(subject="supervisor-1", roles=["SUPERVISOR"], org_units=["G-10"])
    assigned = client.post(f"/api/v1/staff/complaints/{created['complaint_id']}/assignment",
                           json={"unit": "G-10"})
    assert assigned.status_code == 200
    assert assigned.json()["assigned_unit"] == "G-10"
    changed = client.patch(f"/api/v1/staff/complaints/{created['complaint_id']}/status",
                           json={"status": "UNDER_REVIEW"})
    assert changed.status_code == 200
    client.principal.update(org_units=["F-6"])
    assert client.get(f"/api/v1/staff/complaints/{created['complaint_id']}").status_code == 404

def test_citizen_detail_and_timeline_are_owner_scoped_and_redacted(client):
    created = client.post("/api/v1/citizen/complaints", json={
        "category": "GENERAL", "description": "Synthetic timeline test complaint"
    }).json()
    complaint_id = created["complaint_id"]
    detail = client.get(f"/api/v1/citizen/complaints/{complaint_id}")
    assert detail.status_code == 200
    assert detail.json()["reference"] == created["reference"]
    timeline = client.get(f"/api/v1/citizen/complaints/{complaint_id}/timeline")
    assert timeline.status_code == 200
    assert timeline.json()[0]["event"] == "Complaint received"
    assert "actor_subject" not in timeline.text
    client.principal.update(subject="different-citizen")
    assert client.get(f"/api/v1/citizen/complaints/{complaint_id}").status_code == 404
    assert client.get(f"/api/v1/citizen/complaints/{complaint_id}/timeline").status_code == 404

def test_public_service_catalogue_is_available_without_identity(client):
    response = client.get("/api/v1/citizen/services")
    assert response.status_code == 200
    assert {item["code"] for item in response.json()} >= {"GENERAL", "PUBLIC_SAFETY", "OTHER"}

def test_unassigned_intake_requires_explicit_agency_intake_permission(client):
    client.post("/api/v1/citizen/complaints", json={
        "category": "GENERAL", "description": "Synthetic unassigned intake test"
    })
    client.principal.update(subject="unit-supervisor", roles=["SUPERVISOR"], org_units=["G-10"])
    assert client.get("/api/v1/staff/intake").status_code == 403
    client.principal.update(subject="agency-admin", roles=["UNIT_ADMIN"],
                            org_units=["G-10"], agency_intake=True)
    response = client.get("/api/v1/staff/intake")
    assert response.status_code == 200
    assert len(response.json()) == 1


def test_health_endpoints_separate_liveness_and_readiness(client):
    assert client.get("/health/live").json() == {"status": "ok"}
    assert client.get("/health/ready").json() == {"status": "ready"}


def test_readiness_returns_generic_unavailable_when_database_fails(client):
    class BrokenDB:
        def execute(self, statement):
            raise OperationalError("SELECT 1", {}, Exception("sensitive connection detail"))

    def failed_db():
        yield BrokenDB()

    app.dependency_overrides[get_db] = failed_db
    response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {"detail": "Service is not ready."}
    assert "sensitive connection detail" not in response.text


def test_requests_receive_server_generated_correlation_id(client):
    first = client.get("/health/live", headers={"X-Request-ID": "caller-controlled"})
    second = client.get("/health/live")
    first_id = first.headers["x-request-id"]
    second_id = second.headers["x-request-id"]
    assert first_id != "caller-controlled"
    assert first_id != second_id
    import uuid
    assert str(uuid.UUID(first_id)) == first_id
    assert str(uuid.UUID(second_id)) == second_id


def test_access_log_is_structured_and_excludes_query_and_identity_data(client, caplog):
    import json
    import logging

    caplog.set_level(logging.INFO, logger="islamabad_police.api")
    response = client.get(
        "/api/v1/citizen/services?secret-query-marker=do-not-log",
        headers={"Authorization": "Bearer identity-secret-marker"},
    )
    assert response.status_code == 200
    entries = [
        json.loads(record.message)
        for record in caplog.records
        if record.name == "islamabad_police.api" and record.message.startswith("{")
    ]
    assert entries
    entry = entries[-1]
    assert entry["event"] == "http_request"
    assert entry["route"] == "/api/v1/citizen/services"
    assert entry["status_code"] == 200
    assert "do-not-log" not in caplog.text
    assert "identity-secret-marker" not in caplog.text


def test_complaint_submission_idempotency_returns_original_result(client):
    payload = {"category": "GENERAL", "description": "Synthetic retry-safe complaint"}
    headers = {"Idempotency-Key": "citizen-retry-key-0001"}
    first = client.post("/api/v1/citizen/complaints", json=payload, headers=headers)
    retry = client.post("/api/v1/citizen/complaints", json=payload, headers=headers)
    assert first.status_code == retry.status_code == 201
    assert retry.json()["complaint_id"] == first.json()["complaint_id"]
    assert len(client.get("/api/v1/citizen/complaints").json()) == 1


def test_idempotency_key_cannot_be_reused_for_different_payload(client):
    headers = {"Idempotency-Key": "citizen-retry-key-0002"}
    first = client.post("/api/v1/citizen/complaints", json={
        "category": "GENERAL", "description": "Synthetic original request body"
    }, headers=headers)
    conflict = client.post("/api/v1/citizen/complaints", json={
        "category": "TRAFFIC", "description": "Different synthetic request body"
    }, headers=headers)
    assert first.status_code == 201
    assert conflict.status_code == 409
    assert len(client.get("/api/v1/citizen/complaints").json()) == 1


def test_idempotency_keys_are_scoped_to_authenticated_citizen(client):
    headers = {"Idempotency-Key": "citizen-retry-key-0003"}
    payload = {"category": "GENERAL", "description": "Synthetic scoped retry request"}
    first = client.post("/api/v1/citizen/complaints", json=payload, headers=headers)
    client.principal.update(subject="citizen-2")
    second = client.post("/api/v1/citizen/complaints", json=payload, headers=headers)
    assert first.status_code == second.status_code == 201
    assert first.json()["complaint_id"] != second.json()["complaint_id"]


def test_idempotency_key_is_validated_and_only_hash_is_persisted(client):
    malformed = client.post(
        "/api/v1/citizen/complaints",
        json={"category": "GENERAL", "description": "Synthetic malformed key test"},
        headers={"Idempotency-Key": "too-short"},
    )
    assert malformed.status_code == 422

    raw_key = "citizen-retry-key-secret-0004"
    response = client.post(
        "/api/v1/citizen/complaints",
        json={"category": "GENERAL", "description": "Synthetic hashed key test"},
        headers={"Idempotency-Key": raw_key},
    )
    assert response.status_code == 201
    with client.session_factory() as db:
        record = db.scalar(select(ComplaintIdempotency))
        assert record is not None
        assert record.key_hash != raw_key
        assert len(record.key_hash) == 64
        assert record.payload_hash != raw_key

