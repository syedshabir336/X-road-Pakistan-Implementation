import pytest
from fastapi.testclient import TestClient
from app.main import app


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def create_application(client, service_type="AFFIDAVIT"):
    return client.post("/api/v1/balochistan/stamp-services/applications", json={
        "service_type": service_type,
        "instrument_code": "AFFIDAVIT_GENERAL",
        "district": "Quetta",
        "applicant_ref": "synthetic-subject-001",
        "applicant_name": "Demo Applicant",
        "contact": "demo@example.invalid",
        "purpose": "Synthetic test declaration",
        "document_text": "I declare this is a synthetic document for testing only."
    })


def test_health_and_catalogue_do_not_invent_fees(client):
    import app.main as service
    with service.SessionLocal() as db:
        db.query(service.FeeSchedule).delete()
        db.commit()
    assert client.get("/health").json()["mode"] == "SANDBOX"
    catalogue = client.get("/api/v1/balochistan/stamp-services/catalogue").json()
    assert catalogue["fee_status"] == "OFFICIAL_SCHEDULE_NOT_CONFIGURED"
    assert catalogue["services"] == []
    assert catalogue["capabilities"]["treasury_payment"] is False


def test_create_and_submit_application_without_fee_schedule(client):
    created = create_application(client)
    assert created.status_code == 201
    ref = created.json()["reference"]
    assert ref.startswith("BST-") and len(ref) == 31
    submitted = client.post(f"/api/v1/balochistan/stamp-services/applications/{ref}/submit")
    assert submitted.status_code == 200
    assert submitted.json()["status"] == "SUBMITTED"
    assert submitted.json()["next_step"] == "PROVINCIAL_FEE_SCHEDULE_REQUIRED"


def test_payment_is_not_marked_paid_without_treasury_integration(client):
    created = create_application(client, "STAMP_PAPER")
    ref = created.json()["reference"]
    client.post(f"/api/v1/balochistan/stamp-services/applications/{ref}/submit")
    response = client.post(f"/api/v1/balochistan/stamp-services/applications/{ref}/payment-intent")
    assert response.status_code == 409  # no authorized fee schedule is configured


def test_notary_appointment_is_not_misrepresented_as_notarization(client):
    created = create_application(client, "NOTARIZATION")
    ref = created.json()["reference"]
    client.post(f"/api/v1/balochistan/stamp-services/applications/{ref}/submit")
    response = client.post(f"/api/v1/balochistan/stamp-services/applications/{ref}/appointment", json={
        "appointment_at": "2026-12-30T10:00:00+05:00",
        "appointment_location": "District notary office, Quetta"
    })
    assert response.status_code == 200
    assert "notarization" in response.json()["notice"].lower()


def test_unknown_application_is_404(client):
    assert client.get("/api/v1/balochistan/stamp-services/applications/UNKNOWN").status_code == 404


def test_officer_issuance_disabled_without_credentials(client):
    created = create_application(client, "STAMP_PAPER")
    ref = created.json()["reference"]
    response = client.post(f"/api/v1/balochistan/stamp-services/applications/{ref}/officer-review?decision=APPROVE")
    assert response.status_code == 503

def test_authorized_officer_can_publish_a_notified_fee_schedule(client, monkeypatch):
    import app.main as service
    monkeypatch.setattr(service, "OFFICER_API_KEY", "test-officer-secret")
    response = client.post("/api/v1/balochistan/stamp-services/fee-schedules", headers={
        "X-Officer-Key": "test-officer-secret"
    }, json={
        "service_type": "STAMP_PAPER",
        "instrument_code": "TEST_INSTRUMENT",
        "description": "Synthetic approved fee schedule for test",
        "amount_paisa": 50000,
        "effective_from": "2026-01-01",
        "authority_reference": "TEST-NOTIFICATION-001",
        "approved_by": "Test competent authority"
    })
    assert response.status_code == 201
    assert response.json()["amount_paisa"] == 50000
    catalogue = client.get("/api/v1/balochistan/stamp-services/catalogue").json()
    assert catalogue["fee_status"] == "CONFIGURED"
    assert any(item["instrument_code"] == "TEST_INSTRUMENT" for item in catalogue["services"])



def test_officer_review_handles_requested_appointment_without_fake_notarization(client, monkeypatch):
    import app.main as service
    monkeypatch.setattr(service, "OFFICER_API_KEY", "test-officer-secret")
    created = create_application(client, "NOTARIZATION")
    ref = created.json()["reference"]
    client.post(f"/api/v1/balochistan/stamp-services/applications/{ref}/submit")
    client.post(f"/api/v1/balochistan/stamp-services/applications/{ref}/appointment", json={
        "appointment_at": "2026-12-30T10:00:00+05:00",
        "appointment_location": "District notary office, Quetta"
    })
    reviewed = client.post(
        f"/api/v1/balochistan/stamp-services/applications/{ref}/officer-review?decision=APPROVE",
        headers={"X-Officer-Key": "test-officer-secret"},
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["status"] == "APPROVED"
    issued = client.post(
        f"/api/v1/balochistan/stamp-services/applications/{ref}/issue?document_reference=TEST-REF-001",
        headers={"X-Officer-Key": "test-officer-secret"},
    )
    assert issued.status_code == 409
    assert "Notarization cannot be self-issued" in issued.json()["detail"]


def _fee_payload(instrument_code, effective_from, effective_to=None):
    return {
        "service_type": "STAMP_PAPER",
        "instrument_code": instrument_code,
        "description": "Synthetic test fee schedule",
        "amount_paisa": 12500,
        "effective_from": effective_from,
        "effective_to": effective_to,
        "authority_reference": "TEST-NOTIFICATION-DATE",
        "approved_by": "Test competent authority",
    }


def test_fee_schedule_rejects_inverted_effective_dates(client, monkeypatch):
    import app.main as service
    monkeypatch.setattr(service, "OFFICER_API_KEY", "test-officer-secret")
    response = client.post(
        "/api/v1/balochistan/stamp-services/fee-schedules",
        headers={"X-Officer-Key": "test-officer-secret"},
        json=_fee_payload("DATE_ORDER_TEST", "2026-12-31", "2026-01-01"),
    )
    assert response.status_code == 422


def test_fee_schedule_rejects_overlapping_active_periods(client, monkeypatch):
    from datetime import date, timedelta
    import app.main as service
    monkeypatch.setattr(service, "OFFICER_API_KEY", "test-officer-secret")
    start = date.today().isoformat()
    end = (date.today() + timedelta(days=30)).isoformat()
    headers = {"X-Officer-Key": "test-officer-secret"}
    first = client.post(
        "/api/v1/balochistan/stamp-services/fee-schedules",
        headers=headers, json=_fee_payload("OVERLAP_TEST", start, end),
    )
    assert first.status_code == 201
    second = client.post(
        "/api/v1/balochistan/stamp-services/fee-schedules",
        headers=headers, json=_fee_payload("OVERLAP_TEST", end, None),
    )
    assert second.status_code == 409


def test_future_fee_schedule_is_not_quoted_before_effective_date(client, monkeypatch):
    from datetime import date, timedelta
    import app.main as service
    monkeypatch.setattr(service, "OFFICER_API_KEY", "test-officer-secret")
    future = (date.today() + timedelta(days=10)).isoformat()
    response = client.post(
        "/api/v1/balochistan/stamp-services/fee-schedules",
        headers={"X-Officer-Key": "test-officer-secret"},
        json=_fee_payload("FUTURE_FEE_TEST", future),
    )
    assert response.status_code == 201
    catalogue = client.get("/api/v1/balochistan/stamp-services/catalogue").json()
    assert not any(item["instrument_code"] == "FUTURE_FEE_TEST" for item in catalogue["services"])


def test_public_status_lookup_exposes_only_minimal_status_fields(client):
    created = create_application(client)
    ref = created.json()["reference"]
    response = client.get(f"/api/v1/balochistan/stamp-services/applications/{ref}")
    assert response.status_code == 200
    body = response.json()
    assert body["reference"] == ref
    assert body["status"] == "DRAFT"
    assert "applicant_name" not in body
    assert "contact" not in body
    assert "payment_reference" not in body
    assert "treasury_receipt" not in body
    assert "appointment_location" not in body
    assert "issued_document_ref" not in body
    assert "document_text" not in body
