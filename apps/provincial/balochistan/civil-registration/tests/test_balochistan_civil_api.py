import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import balochistan_civil_main as civil
from app.balochistan_civil_auth import hash_password
from app.balochistan_civil_models import BalochistanCivilBase


def payload(event_type="BIRTH", **overrides):
    data = {
        "event_type": event_type, "local_government_code": "LG-DEMO-QTA",
        "event_date": "2025-01-15", "event_place": "Demo Civil Hospital",
        "subject_name": "Amina Demo", "father_or_groom_name": "Imran Demo",
        "mother_or_bride_name": "Sara Demo", "applicant_name": "Imran Demo",
        "applicant_relationship": "Father", "supporting_reference": "DEMO-DOC-001",
    }
    data.update(overrides)
    return data


@pytest.fixture
def api(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    monkeypatch.setattr(civil, "engine", engine)
    monkeypatch.setattr(civil, "SessionLocal", sessionmaker(bind=engine, autoflush=False, autocommit=False))
    monkeypatch.setenv("BALOCHISTAN_CIVIL_AUTH_SECRET", "test-suite-secret-with-at-least-32-bytes")
    monkeypatch.setenv("BALOCHISTAN_CIVIL_REQUIRE_XROAD_CLIENT", "true")
    monkeypatch.setenv("BALOCHISTAN_CIVIL_XROAD_ALLOWED_CLIENTS", "TEST/GOV/PK-DEMO-FEDERAL/IDENTITY-PORTAL")
    users = {
        "prov": {"subject": "Test Provincial Admin", "roles": ["PROVINCIAL_ADMIN"], **hash_password("provincial-test-password")},
        "reg": {"subject": "Demo Registrar", "roles": ["REGISTRAR"], "office_code": "LG-DEMO-QTA", **hash_password("registrar-test-password")},
        "audit": {"subject": "Demo Auditor", "roles": ["AUDITOR"], "office_code": "LG-DEMO-QTA", **hash_password("auditor-test-password")},
        "district": {"subject": "District Admin", "roles": ["DISTRICT_ADMIN"], "district_code": "BA-SYN-GWD", **hash_password("district-test-password")},
        "district2": {"subject": "District Verifier", "roles": ["DISTRICT_ADMIN"], "district_code": "BA-SYN-GWD", **hash_password("district2-test-password")},
        "district3": {"subject": "District Approver", "roles": ["DISTRICT_ADMIN"], "district_code": "BA-SYN-GWD", **hash_password("district3-test-password")},
    }
    monkeypatch.setenv("BALOCHISTAN_CIVIL_BOOTSTRAP_USERS", json.dumps(users))
    BalochistanCivilBase.metadata.create_all(bind=engine)
    try:
        with TestClient(civil.app) as client:
            headers = {}
            for name, password in [("prov", "provincial-test-password"), ("reg", "registrar-test-password"), ("audit", "auditor-test-password"), ("district", "district-test-password"), ("district2", "district2-test-password"), ("district3", "district3-test-password")]:
                token_response = client.post("/auth/token", json={"username": name, "password": password})
                assert token_response.status_code == 200
                headers[name] = {"Authorization": "Bearer " + token_response.json()["access_token"], "X-Road-Client": "TEST/GOV/PK-DEMO-FEDERAL/IDENTITY-PORTAL"}
            yield client, headers
    finally:
        engine.dispose()


def test_birth_registration_and_workflow(api):
    client, headers = api
    created = client.post("/api/v1/balochistan/civil-registrations", json=payload(), headers=headers["prov"])
    assert created.status_code == 201
    record = created.json()
    assert record["event_type"] == "BIRTH" and record["status"] == "SUBMITTED"
    assert record["data_classification"] == "SYNTHETIC"
    url = f"/api/v1/balochistan/civil-registrations/{record['registration_id']}/workflow"
    for action, expected in [("START_REVIEW", "UNDER_REVIEW"), ("APPROVE", "APPROVED"), ("ISSUE_CERTIFICATE", "CERTIFICATE_ISSUED")]:
        result = client.post(url, json={"action": action, "actor": "forged"}, headers=headers["prov"])
        assert result.status_code == 200 and result.json()["status"] == expected
    assert result.json()["certificate_number"].startswith("BA-DEMO-BRC-")
    history = client.get(f"/api/v1/balochistan/civil-registrations/{record['registration_id']}/history", headers=headers["prov"])
    assert history.status_code == 200 and len(history.json()) == 4
    assert history.json()[1]["actor"] == "Test Provincial Admin"


def test_unknown_local_government_office_is_rejected(api):
    client, headers = api
    response = client.post("/api/v1/balochistan/civil-registrations", json=payload(local_government_code="LG-NOT-REGISTERED"), headers=headers["prov"])
    assert response.status_code == 422


def test_registration_uses_directory_office_details(api):
    client, headers = api
    response = client.post("/api/v1/balochistan/civil-registrations", json=payload(), headers=headers["prov"])
    assert response.status_code == 201
    record = response.json()
    assert record["local_government_name"] == "Quetta Municipal Corporation (Demo)"
    assert record["district_code"] == "BA-SYN-QTA"
    assert record["tehsil_or_town"] == "Quetta (Demo)"


def test_marriage_requires_both_parties(api):
    client, headers = api
    response = client.post("/api/v1/balochistan/civil-registrations", json=payload("MARRIAGE", mother_or_bride_name=None), headers=headers["prov"])
    assert response.status_code == 422


def test_death_registration_and_invalid_transition(api):
    client, headers = api
    created = client.post("/api/v1/balochistan/civil-registrations", json=payload("DEATH"), headers=headers["prov"])
    assert created.status_code == 201
    url = f"/api/v1/balochistan/civil-registrations/{created.json()['registration_id']}/workflow"
    invalid = client.post(url, json={"action": "ISSUE_CERTIFICATE"}, headers=headers["prov"])
    assert invalid.status_code == 409


def test_registration_filters_by_event_type(api):
    client, headers = api
    client.post("/api/v1/balochistan/civil-registrations", json=payload("DEATH"), headers=headers["prov"])
    response = client.get("/api/v1/balochistan/civil-registrations", params={"event_type": "MARRIAGE"}, headers=headers["prov"])
    assert response.status_code == 200
    assert all(row["event_type"] == "MARRIAGE" for row in response.json())


def test_civil_openapi_descriptor(api):
    client, _ = api
    spec = client.get("/xroad/openapi.json").json()
    assert spec["openapi"] == "3.0.3"
    assert "/api/v1/balochistan/civil-registrations" in spec["paths"]
    assert "/api/v1/balochistan/domicile/applications" in spec["paths"]
    assert "/api/v1/balochistan/domicile/verify/{token}" in spec["paths"]


def test_local_government_office_hierarchy_is_demo_labelled(api):
    client, headers = api
    response = client.get("/api/v1/balochistan/local-government-offices", headers=headers["prov"])
    assert response.status_code == 200
    offices = response.json()
    assert {office["office_type"] for office in offices} == {
        "MUNICIPAL_CORPORATION", "MUNICIPAL_COMMITTEE", "TOWN_COMMITTEE", "DISTRICT_COUNCIL",
    }
    assert all(office["is_demo"] and office["data_classification"] == "SYNTHETIC" for office in offices)


def test_protected_routes_require_authentication(api):
    client, _ = api
    assert client.get("/api/v1/balochistan/civil-registrations", headers={"X-Road-Client": "TEST/GOV/PK-DEMO-FEDERAL/IDENTITY-PORTAL"}).status_code == 401


def test_auditor_cannot_submit_registration(api):
    client, headers = api
    response = client.post("/api/v1/balochistan/civil-registrations", json=payload(), headers=headers["audit"])
    assert response.status_code == 403


def test_registrar_scope_allows_assigned_office_and_denies_another(api):
    client, headers = api
    quetta = client.post("/api/v1/balochistan/civil-registrations", json=payload(), headers=headers["prov"])
    assert quetta.status_code == 201
    allowed = client.get("/api/v1/balochistan/civil-registrations/" + quetta.json()["registration_id"], headers=headers["reg"])
    assert allowed.status_code == 200
    gwadar = client.post("/api/v1/balochistan/civil-registrations", json=payload(local_government_code="LG-DEMO-GWD"), headers=headers["prov"])
    assert gwadar.status_code == 201
    denied = client.get("/api/v1/balochistan/civil-registrations/" + gwadar.json()["registration_id"], headers=headers["reg"])
    assert denied.status_code == 403


def test_district_admin_cannot_access_record_outside_assigned_district(api):
    client, headers = api
    quetta = client.post("/api/v1/balochistan/civil-registrations", json=payload(), headers=headers["prov"])
    assert quetta.status_code == 201
    denied = client.get("/api/v1/balochistan/civil-registrations/" + quetta.json()["registration_id"], headers=headers["district"])
    assert denied.status_code == 403


def test_auditor_cannot_change_workflow(api):
    client, headers = api
    created = client.post("/api/v1/balochistan/civil-registrations", json=payload(), headers=headers["prov"])
    assert created.status_code == 201
    url = "/api/v1/balochistan/civil-registrations/" + created.json()["registration_id"] + "/workflow"
    denied = client.post(url, json={"action": "START_REVIEW"}, headers=headers["audit"])
    assert denied.status_code == 403


def domicile_payload(**overrides):
    data = {
        "certificate_type": "DOMICILE",
        "applicant_name": "Amina Demo",
        "cnic_last4": "1234",
        "identity_verification_ref": "NADRA-DEMO-REF-0001",
        "district_code": "BA-SYN-GWD",
        "tehsil_or_town": "Gwadar (Demo)",
        "permanent_address": "Demo permanent address, Gwadar",
        "current_address": "Demo current address, Gwadar",
        "document_references": ["vault-demo-doc-0001", "vault-demo-doc-0002"],
        "policy_version": "BALOCHISTAN-DOMICILE-DEMO-1",
    }
    data.update(overrides)
    return data


def test_domicile_application_review_issue_and_public_verification(api):
    client, headers = api
    submitted = client.post("/api/v1/balochistan/domicile/applications", json=domicile_payload(), headers=headers["prov"])
    assert submitted.status_code == 201
    application = submitted.json()
    assert application["certificate_type"] == "DOMICILE"
    assert application["status"] == "SUBMITTED"
    app_id = application["application_id"]
    workflow = f"/api/v1/balochistan/domicile/applications/{app_id}/workflow"

    started = client.post(workflow, json={"action": "START_REVIEW"}, headers=headers["district"])
    assert started.status_code == 200 and started.json()["status"] == "UNDER_REVIEW"
    verified = client.post(workflow, json={"action": "FIELD_VERIFY", "note": "Demo residence evidence checked."}, headers=headers["district2"])
    assert verified.status_code == 200 and verified.json()["status"] == "FIELD_VERIFIED"
    approved = client.post(workflow, json={"action": "APPROVE"}, headers=headers["district3"])
    assert approved.status_code == 200 and approved.json()["status"] == "APPROVED"
    issuer_blocked = client.post(workflow, json={"action": "ISSUE"}, headers=headers["district3"])
    assert issuer_blocked.status_code == 403
    issued = client.post(workflow, json={"action": "ISSUE"}, headers=headers["district"])
    assert issued.status_code == 200 and issued.json()["status"] == "CERTIFICATE_ISSUED"
    assert issued.json()["certificate_number"].startswith("BA-DOMICILE-")
    token = issued.json()["verification_token"]
    public = client.get(f"/api/v1/balochistan/domicile/verify/{token}")
    assert public.status_code == 200 and public.json()["status"] == "VALID"
    assert "applicant_name" not in public.json() and "cnic_last4" not in public.json()


def test_local_certificate_is_a_distinct_type_and_rejects_url_documents(api):
    client, headers = api
    invalid = client.post("/api/v1/balochistan/domicile/applications",
        json=domicile_payload(certificate_type="LOCAL", document_references=["https://example.test/file"]),
        headers=headers["prov"])
    assert invalid.status_code == 422
    valid = client.post("/api/v1/balochistan/domicile/applications",
        json=domicile_payload(certificate_type="LOCAL"), headers=headers["prov"])
    assert valid.status_code == 201 and valid.json()["certificate_type"] == "LOCAL"


def test_domicile_district_scope_and_audit_history(api):
    client, headers = api
    created = client.post("/api/v1/balochistan/domicile/applications", json=domicile_payload(), headers=headers["prov"])
    app_id = created.json()["application_id"]
    denied = client.get(f"/api/v1/balochistan/domicile/applications/{app_id}", headers=headers["reg"])
    assert denied.status_code == 403
    history = client.get(f"/api/v1/balochistan/domicile/applications/{app_id}/history", headers=headers["prov"])
    assert history.status_code == 200 and history.json()[0]["action"] == "SUBMITTED"
