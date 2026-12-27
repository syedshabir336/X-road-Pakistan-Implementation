import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    # Never point tests at the developer's default sandbox database. Each test
    # gets a fresh SQLite file, including when run locally or in parallel CI.
    import app.main as service

    monkeypatch.setenv("BALOCHISTAN_MFA_ENCRYPTION_KEY", "YWFhYWFhYWFhYWFhYWFhYWFhYWFhYWFhYWFhYWFhYWE=")
    original_engine = service.engine
    test_engine = create_engine(
        f"sqlite:///{tmp_path / 'stamp-services-test.db'}",
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )
    monkeypatch.setattr(service, "engine", test_engine)
    service.SessionLocal.configure(bind=test_engine)
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        service.SessionLocal.configure(bind=original_engine)
        test_engine.dispose()



def _totp_for_test(secret):
    import base64
    import hashlib
    import hmac
    import struct
    import time
    key = base64.b32decode(secret + "=" * ((8 - len(secret) % 8) % 8))
    counter = int(time.time() // 30)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{binary % 1_000_000:06d}"


def _finish_mfa_enrollment(client, access_token):
    headers = {"Authorization": "Bearer " + access_token}
    setup = client.post("/api/v1/balochistan/stamp-services/officer-mfa/setup", headers=headers)
    assert setup.status_code == 200
    secret = setup.json()["secret"]
    confirmed = client.post("/api/v1/balochistan/stamp-services/officer-mfa/confirm",
        headers=headers, json={"totp_code": _totp_for_test(secret)})
    assert confirmed.status_code == 200
    return secret


def _login_with_mfa(client, username, password, monkeypatch):
    import app.main as service
    with service.SessionLocal() as db:
        account = db.query(service.OfficerAccount).filter_by(username=username).one()
        secret = service._officer_mfa_secret(account) if account.mfa_enabled else None
    if secret is None:
        initial = client.post("/api/v1/balochistan/stamp-services/officer-session",
            json={"username": username, "password": password})
        assert initial.status_code == 200
        assert initial.json()["mfa_enrollment_required"] is True
        secret = _finish_mfa_enrollment(client, initial.json()["access_token"])
    login = client.post("/api/v1/balochistan/stamp-services/officer-session", json={
        "username": username, "password": password, "totp_code": _totp_for_test(secret)
    })
    assert login.status_code == 200
    return {"Authorization": "Bearer " + login.json()["access_token"]}


def officer_headers(client, monkeypatch):
    monkeypatch.setenv("BALOCHISTAN_MFA_ENCRYPTION_KEY", "YWFhYWFhYWFhYWFhYWFhYWFhYWFhYWFhYWFhYWFhYWE=")
    monkeypatch.setenv("BALOCHISTAN_OFFICER_BOOTSTRAP_SECRET", "test-bootstrap-secret")
    import app.main as service
    with service.SessionLocal() as db:
        exists = db.query(service.OfficerAccount).filter_by(username="provincial-admin").first()
    if exists is None:
        bootstrapped = client.post(
            "/api/v1/balochistan/stamp-services/officers/bootstrap",
            headers={"X-Bootstrap-Secret": "test-bootstrap-secret"},
            json={"username": "provincial-admin", "display_name": "Test Provincial Admin",
                  "password": "test-admin-password-123"},
        )
        assert bootstrapped.status_code == 201
    return _login_with_mfa(client, "provincial-admin", "test-admin-password-123", monkeypatch)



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



def test_appointment_rejects_datetime_without_timezone(client):
    created = create_application(client, "NOTARIZATION")
    ref = created.json()["reference"]
    client.post(f"/api/v1/balochistan/stamp-services/applications/{ref}/submit")
    response = client.post(f"/api/v1/balochistan/stamp-services/applications/{ref}/appointment", json={
        "appointment_at": "2026-12-30T10:00:00",
        "appointment_location": "District notary office, Quetta",
    })
    assert response.status_code == 422


def test_appointment_rejects_past_datetime(client):
    from datetime import datetime, timedelta, timezone
    created = create_application(client, "NOTARIZATION")
    ref = created.json()["reference"]
    client.post(f"/api/v1/balochistan/stamp-services/applications/{ref}/submit")
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    response = client.post(f"/api/v1/balochistan/stamp-services/applications/{ref}/appointment", json={
        "appointment_at": past,
        "appointment_location": "District notary office, Quetta",
    })
    assert response.status_code == 422

def test_unknown_application_is_404(client):
    assert client.get("/api/v1/balochistan/stamp-services/applications/UNKNOWN").status_code == 404


def test_officer_issuance_disabled_without_credentials(client):
    created = create_application(client, "STAMP_PAPER")
    ref = created.json()["reference"]
    response = client.post(f"/api/v1/balochistan/stamp-services/applications/{ref}/officer-review?decision=APPROVE")
    assert response.status_code == 401

def test_authorized_officer_can_publish_a_notified_fee_schedule(client, monkeypatch):
    import app.main as service
    headers = officer_headers(client, monkeypatch)
    response = client.post("/api/v1/balochistan/stamp-services/fee-schedules", headers={
        "Authorization": headers["Authorization"]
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
    headers = officer_headers(client, monkeypatch)
    created = create_application(client, "NOTARIZATION")
    ref = created.json()["reference"]
    client.post(f"/api/v1/balochistan/stamp-services/applications/{ref}/submit")
    client.post(f"/api/v1/balochistan/stamp-services/applications/{ref}/appointment", json={
        "appointment_at": "2026-12-30T10:00:00+05:00",
        "appointment_location": "District notary office, Quetta"
    })
    reviewed = client.post(
        f"/api/v1/balochistan/stamp-services/applications/{ref}/officer-review?decision=APPROVE",
        headers=headers,
    )
    assert reviewed.status_code == 200
    assert reviewed.json()["status"] == "APPROVED"
    issued = client.post(
        f"/api/v1/balochistan/stamp-services/applications/{ref}/issue?document_reference=TEST-REF-001",
        headers=headers,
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
    headers = officer_headers(client, monkeypatch)
    response = client.post(
        "/api/v1/balochistan/stamp-services/fee-schedules",
        headers=headers,
        json=_fee_payload("DATE_ORDER_TEST", "2026-12-31", "2026-01-01"),
    )
    assert response.status_code == 422


def test_fee_schedule_rejects_overlapping_active_periods(client, monkeypatch):
    from datetime import timedelta
    import app.main as service
    headers = officer_headers(client, monkeypatch)
    start_date = service.pakistan_today()
    start = start_date.isoformat()
    end = (start_date + timedelta(days=30)).isoformat()
    headers = officer_headers(client, monkeypatch)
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
    from datetime import timedelta
    import app.main as service
    headers = officer_headers(client, monkeypatch)
    future = (service.pakistan_today() + timedelta(days=10)).isoformat()
    response = client.post(
        "/api/v1/balochistan/stamp-services/fee-schedules",
        headers=headers,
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


def _prepare_fee_due(client, monkeypatch, fee=50000):
    import app.main as service
    created = create_application(client, "STAMP_PAPER")
    ref = created.json()["reference"]
    with service.SessionLocal() as db:
        record = db.query(service.Application).filter_by(reference=ref).one()
        record.status = service.ApplicationStatus.fee_due.value
        record.fee_paisa = fee
        db.commit()
    monkeypatch.setattr(service, "TREASURY_WEBHOOK_SECRET", "test-treasury-secret")
    return ref


def _post_signed_treasury_event(client, payload, secret="test-treasury-secret", signature_override=None):
    import hashlib
    import hmac
    import json
    raw = json.dumps(payload, separators=(",", ":")).encode()
    signature = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    if signature_override is not None:
        signature = signature_override
    return client.post(
        "/api/v1/balochistan/stamp-services/treasury/webhook",
        content=raw,
        headers={"Content-Type": "application/json", "X-Treasury-Signature": signature},
    )


def _treasury_payload(ref, payment_ref="PAY-TEST-001", receipt="RCPT-TEST-001", amount=50000):
    return {
        "application_reference": ref,
        "payment_reference": payment_ref,
        "treasury_receipt": receipt,
        "amount_paisa": amount,
        "currency": "PKR",
        "result": "SUCCESS",
    }


def test_treasury_webhook_rejects_invalid_signature(client, monkeypatch):
    ref = _prepare_fee_due(client, monkeypatch)
    response = _post_signed_treasury_event(
        client, _treasury_payload(ref), signature_override="invalid-signature"
    )
    assert response.status_code == 401


def test_treasury_webhook_rejects_amount_mismatch(client, monkeypatch):
    ref = _prepare_fee_due(client, monkeypatch)
    response = _post_signed_treasury_event(client, _treasury_payload(ref, amount=49999))
    assert response.status_code == 409
    assert "does not match" in response.json()["detail"]


def test_treasury_webhook_is_idempotent_only_for_exact_same_callback(client, monkeypatch):
    ref = _prepare_fee_due(client, monkeypatch)
    payload = _treasury_payload(ref)
    first = _post_signed_treasury_event(client, payload)
    assert first.status_code == 200
    assert first.json()["status"] == "PAID"
    replay = _post_signed_treasury_event(client, payload)
    assert replay.status_code == 200
    assert replay.json()["idempotent"] is True
    altered = _post_signed_treasury_event(
        client, _treasury_payload(ref, payment_ref="PAY-OTHER-002")
    )
    assert altered.status_code == 409


def test_treasury_webhook_rejects_receipt_reuse_on_another_application(client, monkeypatch):
    first_ref = _prepare_fee_due(client, monkeypatch)
    second_ref = _prepare_fee_due(client, monkeypatch)
    first = _post_signed_treasury_event(
        client, _treasury_payload(first_ref, payment_ref="PAY-UNIQUE-101", receipt="RCPT-REUSE-101")
    )
    assert first.status_code == 200
    second = _post_signed_treasury_event(
        client, _treasury_payload(second_ref, payment_ref="PAY-UNIQUE-102", receipt="RCPT-REUSE-101")
    )
    assert second.status_code == 409
    assert "already been used" in second.json()["detail"]


def test_treasury_webhook_rejects_payment_reference_reuse_on_another_application(client, monkeypatch):
    first_ref = _prepare_fee_due(client, monkeypatch)
    second_ref = _prepare_fee_due(client, monkeypatch)
    first = _post_signed_treasury_event(
        client, _treasury_payload(first_ref, payment_ref="PAY-REUSE-201", receipt="RCPT-UNIQUE-201")
    )
    assert first.status_code == 200
    second = _post_signed_treasury_event(
        client, _treasury_payload(second_ref, payment_ref="PAY-REUSE-201", receipt="RCPT-UNIQUE-202")
    )
    assert second.status_code == 409



def test_fee_schedule_rejects_impossible_calendar_date(client, monkeypatch):
    import app.main as service
    headers = officer_headers(client, monkeypatch)
    response = client.post(
        "/api/v1/balochistan/stamp-services/fee-schedules",
        headers=headers,
        json=_fee_payload("INVALID_CALENDAR_TEST", "2026-02-30"),
    )
    assert response.status_code == 422


def test_fee_validity_uses_pakistan_civil_date(client, monkeypatch):
    from datetime import date
    import app.main as service
    monkeypatch.setattr(service, "pakistan_today", lambda: date(2026, 12, 27))
    headers = officer_headers(client, monkeypatch)
    response = client.post(
        "/api/v1/balochistan/stamp-services/fee-schedules",
        headers=headers,
        json=_fee_payload("PAKISTAN_DATE_TEST", "2026-12-28"),
    )
    assert response.status_code == 201
    catalogue = client.get("/api/v1/balochistan/stamp-services/catalogue").json()
    assert not any(item["instrument_code"] == "PAKISTAN_DATE_TEST" for item in catalogue["services"])



def test_application_audit_history_requires_officer_and_returns_events(client, monkeypatch):
    import app.main as service
    created = create_application(client)
    ref = created.json()["reference"]
    denied = client.get(f"/api/v1/balochistan/stamp-services/applications/{ref}/audit")
    assert denied.status_code == 401
    headers = officer_headers(client, monkeypatch)
    response = client.get(
        f"/api/v1/balochistan/stamp-services/applications/{ref}/audit?limit=10",
        headers=headers,
    )
    assert response.status_code == 200
    events = response.json()["events"]
    assert len(events) == 1
    assert events[0]["event"] == "APPLICATION_CREATED"
    assert events[0]["actor_ref"] == "synthetic-subject-001"
    assert response.json()["integrity"]["valid"] is True
    assert len(events[0]["event_hash"]) == 64


def test_application_audit_history_rejects_invalid_limit(client, monkeypatch):
    import app.main as service
    headers = officer_headers(client, monkeypatch)
    created = create_application(client)
    ref = created.json()["reference"]
    response = client.get(
        f"/api/v1/balochistan/stamp-services/applications/{ref}/audit?limit=500",
        headers=headers,
    )
    assert response.status_code == 422



def test_audit_hash_chain_links_events_and_detects_tampering(client, monkeypatch):
    import app.main as service
    headers = officer_headers(client, monkeypatch)
    created = create_application(client)
    ref = created.json()["reference"]
    submitted = client.post(
        f"/api/v1/balochistan/stamp-services/applications/{ref}/submit"
    )
    assert submitted.status_code == 200
    url = f"/api/v1/balochistan/stamp-services/applications/{ref}/audit"
    headers = officer_headers(client, monkeypatch)
    response = client.get(url, headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["integrity"]["valid"] is True
    assert len(body["events"]) == 2
    assert body["events"][1]["previous_hash"] == body["events"][0]["event_hash"]
    paged = client.get(url + "?limit=1", headers=headers).json()
    assert len(paged["events"]) == 1
    assert paged["integrity"]["valid"] is True

    with service.SessionLocal() as db:
        first_event = db.query(service.AuditEvent).filter_by(application_ref=ref).order_by(
            service.AuditEvent.id.asc()
        ).first()
        first_event.detail = '{"tampered":true}'
        db.commit()

    tampered = client.get(url, headers=headers)
    assert tampered.status_code == 200
    assert tampered.json()["integrity"]["valid"] is False
    assert tampered.json()["integrity"]["failed_event_id"] is not None


def test_officer_roles_district_scope_and_revocation(client, monkeypatch):
    admin_headers = officer_headers(client, monkeypatch)
    created = client.post("/api/v1/balochistan/stamp-services/officers", headers=admin_headers, json={
        "username": "quetta-reviewer", "display_name": "Quetta Reviewer",
        "password": "reviewer-password-123", "role": "district_officer", "district": "Quetta",
    })
    assert created.status_code == 201
    district_headers = _login_with_mfa(client, "quetta-reviewer", "reviewer-password-123", monkeypatch)

    quetta = create_application(client)
    quetta_ref = quetta.json()["reference"]
    review = client.post(
        f"/api/v1/balochistan/stamp-services/applications/{quetta_ref}/officer-review?decision=REVIEW",
        headers=district_headers,
    )
    assert review.status_code == 200

    gwadar_payload = {
        "service_type": "AFFIDAVIT", "instrument_code": "AFFIDAVIT_GENERAL",
        "district": "Gwadar", "applicant_ref": "synthetic-subject-002",
        "applicant_name": "Demo Applicant", "contact": "demo@example.invalid",
        "purpose": "Synthetic test declaration",
        "document_text": "I declare this is a synthetic document for testing only.",
    }
    gwadar = client.post("/api/v1/balochistan/stamp-services/applications", json=gwadar_payload)
    denied = client.post(
        f"/api/v1/balochistan/stamp-services/applications/{gwadar.json()['reference']}/officer-review?decision=REVIEW",
        headers=district_headers,
    )
    assert denied.status_code == 403

    forbidden_fee = client.post(
        "/api/v1/balochistan/stamp-services/fee-schedules", headers=district_headers,
        json=_fee_payload("RBAC_DENIED", "2026-01-01"),
    )
    assert forbidden_fee.status_code == 403

    revoked = client.delete(
        "/api/v1/balochistan/stamp-services/officers/quetta-reviewer", headers=admin_headers,
    )
    assert revoked.status_code == 200
    after_revoke = client.post(
        f"/api/v1/balochistan/stamp-services/applications/{quetta_ref}/officer-review?decision=REVIEW",
        headers=district_headers,
    )
    assert after_revoke.status_code == 401


def test_officer_bootstrap_is_one_time_and_passwords_are_not_returned(client, monkeypatch):
    monkeypatch.setenv("BALOCHISTAN_OFFICER_BOOTSTRAP_SECRET", "test-bootstrap-secret")
    payload = {"username": "root-admin", "display_name": "Root Admin", "password": "strong-password-123"}
    first = client.post("/api/v1/balochistan/stamp-services/officers/bootstrap",
        headers={"X-Bootstrap-Secret": "test-bootstrap-secret"}, json=payload)
    assert first.status_code == 201
    second = client.post("/api/v1/balochistan/stamp-services/officers/bootstrap",
        headers={"X-Bootstrap-Secret": "test-bootstrap-secret"}, json=payload)
    assert second.status_code == 409
    login = client.post("/api/v1/balochistan/stamp-services/officer-session", json={
        "username": "root-admin", "password": "strong-password-123",
    })
    assert login.status_code == 200
    assert login.json()["mfa_enrollment_required"] is True
    _finish_mfa_enrollment(client, login.json()["access_token"])
    secret = login.json()
    import app.main as service
    with service.SessionLocal() as db:
        account = db.query(service.OfficerAccount).filter_by(username="root-admin").one()
        totp_secret = service._officer_mfa_secret(account)
    login = client.post("/api/v1/balochistan/stamp-services/officer-session", json={
        "username": "root-admin", "password": "strong-password-123", "totp_code": _totp_for_test(totp_secret),
    })
    assert login.status_code == 200
    listed = client.get("/api/v1/balochistan/stamp-services/officers",
        headers={"Authorization": "Bearer " + login.json()["access_token"]})
    assert listed.status_code == 200
    assert "password_hash" not in listed.text
    assert "strong-password-123" not in listed.text


def test_officer_logout_revokes_session(client, monkeypatch):
    headers = officer_headers(client, monkeypatch)
    logout = client.delete("/api/v1/balochistan/stamp-services/officer-session", headers=headers)
    assert logout.status_code == 200
    created = create_application(client)
    response = client.get(
        f"/api/v1/balochistan/stamp-services/applications/{created.json()['reference']}/audit",
        headers=headers,
    )
    assert response.status_code == 401




def test_officer_login_requires_totp_after_enrollment(client, monkeypatch):
    monkeypatch.setenv("BALOCHISTAN_OFFICER_BOOTSTRAP_SECRET", "test-bootstrap-secret")
    bootstrapped = client.post(
        "/api/v1/balochistan/stamp-services/officers/bootstrap",
        headers={"X-Bootstrap-Secret": "test-bootstrap-secret"},
        json={"username": "mfa-admin", "display_name": "MFA Admin", "password": "mfa-admin-password-123"},
    )
    assert bootstrapped.status_code == 201
    initial = client.post("/api/v1/balochistan/stamp-services/officer-session", json={
        "username": "mfa-admin", "password": "mfa-admin-password-123",
    })
    assert initial.status_code == 200
    assert initial.json()["mfa_enrollment_required"] is True
    enrollment_headers = {"Authorization": "Bearer " + initial.json()["access_token"]}
    blocked = client.get("/api/v1/balochistan/stamp-services/officers", headers=enrollment_headers)
    assert blocked.status_code == 403
    secret = _finish_mfa_enrollment(client, initial.json()["access_token"])

    no_code = client.post("/api/v1/balochistan/stamp-services/officer-session", json={
        "username": "mfa-admin", "password": "mfa-admin-password-123",
    })
    assert no_code.status_code == 401
    valid = client.post("/api/v1/balochistan/stamp-services/officer-session", json={
        "username": "mfa-admin", "password": "mfa-admin-password-123",
        "totp_code": _totp_for_test(secret),
    })
    assert valid.status_code == 200
    allowed = client.get("/api/v1/balochistan/stamp-services/officers",
        headers={"Authorization": "Bearer " + valid.json()["access_token"]})
    assert allowed.status_code == 200


def test_officer_login_throttles_after_five_failed_attempts(client, monkeypatch):
    monkeypatch.setenv("BALOCHISTAN_OFFICER_BOOTSTRAP_SECRET", "test-bootstrap-secret")
    bootstrapped = client.post(
        "/api/v1/balochistan/stamp-services/officers/bootstrap",
        headers={"X-Bootstrap-Secret": "test-bootstrap-secret"},
        json={"username": "throttle-admin", "display_name": "Throttle Admin", "password": "throttle-admin-password-123"},
    )
    assert bootstrapped.status_code == 201
    for attempt in range(5):
        response = client.post("/api/v1/balochistan/stamp-services/officer-session", json={
            "username": "throttle-admin", "password": "incorrect-password",
        })
        assert response.status_code == (429 if attempt == 4 else 401), attempt
    locked = client.post("/api/v1/balochistan/stamp-services/officer-session", json={
        "username": "throttle-admin", "password": "throttle-admin-password-123",
    })
    assert locked.status_code == 429
    assert int(locked.headers["Retry-After"]) > 0
