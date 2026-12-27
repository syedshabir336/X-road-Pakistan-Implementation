import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import business_registry_main as registry
from app.business_registry_partnerships import PartnershipBase, PartnershipApplication, PartnershipWorkflowEvent


@pytest.fixture()
def client(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    PartnershipBase.metadata.create_all(engine)
    monkeypatch.setattr(registry, "SessionLocal", TestingSession)
    monkeypatch.setenv("BUSINESS_REGISTRY_ALLOW_UNAUTHENTICATED_DEMO", "true")
    monkeypatch.setattr(registry, "OIDC_REQUIRED", False)
    monkeypatch.setenv("BUSINESS_REGISTRY_ADMIN_KEY", "test-registrar-key")
    with TestClient(registry.app) as test_client:
        yield test_client
    PartnershipBase.metadata.drop_all(engine)


def application_payload():
    return {
        "firm_name": "Makran Synthetic Traders",
        "principal_place_of_business": "Synthetic Office, Quetta",
        "other_places_of_business": ["Synthetic Branch, Gwadar"],
        "partners": [
            {"full_name": "Partner One", "address": "Synthetic Address One, Quetta",
             "joined_on": "2026-01-01", "synthetic_identity_reference": "SYN-P-001", "signature_attested": True},
            {"full_name": "Partner Two", "address": "Synthetic Address Two, Gwadar",
             "joined_on": "2026-01-01", "synthetic_identity_reference": "SYN-P-002", "signature_attested": True},
        ],
        "firm_duration": "At will",
        "signature_mode": "PARTNERS",
        "authorised_agents": [],
        "prescribed_verification": {"verified": True, "method": "SYNTHETIC_ATTESTATION"},
        "evidence": [{
            "category": "PARTNERSHIP_DEED", "file_name": "synthetic-deed.pdf",
            "media_type": "application/pdf", "sha256": "a" * 64,
            "storage_reference": "synthetic://evidence/deed-001"
        }],
        "applicant_declaration": {"accepted": True, "version": "balochistan-partnership-v1"}
    }


def registrar_headers():
    # Legacy development credential is intentionally universal and must never be
    # used in production. OIDC tests below verify province/authority scoping.
    return {"X-Registry-Admin-Key": "test-registrar-key"}


def test_applicant_draft_submit_and_registrar_decision_is_attributed(client, monkeypatch):
    payload = application_payload()
    created = client.post("/api/v1/business-registry/balochistan/partnership-applications", json=payload)
    assert created.status_code == 201
    record = created.json()
    assert record["status"] == "DRAFT"
    assert record["applicant_reference"] == "SYNTHETIC-DEMO-APPLICANT"

    submitted = client.post(f"/api/v1/business-registry/balochistan/partnership-applications/{record['application_id']}/submit")
    assert submitted.status_code == 200 and submitted.json()["status"] == "SUBMITTED"

    monkeypatch.setattr(registry, "OIDC_REQUIRED", True)
    def verified(authorization):
        if authorization == "Bearer registrar":
            return {"sub": "reg-001", "registrar_id": "BALOCHISTAN-REG-001",
                    "roles": ["REGISTRAR"], "authority": "PROVINCIAL_REGISTRAR", "province": "BALOCHISTAN"}
        raise registry.HTTPException(status_code=401, detail="Invalid token.")
    monkeypatch.setattr(registry, "verified_oidc", verified)
    headers = {"Authorization": "Bearer registrar"}
    queue = client.get("/api/v1/business-registry/balochistan/partnership-applications/registrar/queue", headers=headers)
    assert queue.status_code == 200 and len(queue.json()) == 1

    reviewed = client.post(f"/api/v1/business-registry/balochistan/partnership-applications/{record['application_id']}/review", headers=headers)
    assert reviewed.status_code == 200 and reviewed.json()["status"] == "UNDER_REVIEW"
    decision = client.post(f"/api/v1/business-registry/balochistan/partnership-applications/{record['application_id']}/decision",
        headers=headers, json={"decision": "REGISTER", "registrar_note": "Recorded by competent synthetic registrar.",
                               "official_registration_number": "BALOCHISTAN-SYN-0001"})
    assert decision.status_code == 200
    assert decision.json()["status"] == "REGISTERED"
    assert decision.json()["decision_actor"] == "BALOCHISTAN-REG-001"
    assert decision.json()["official_registration_number"] == "BALOCHISTAN-SYN-0001"


def test_invalid_partner_signatures_are_rejected(client):
    payload = application_payload()
    payload["partners"][1]["signature_attested"] = False
    response = client.post("/api/v1/business-registry/balochistan/partnership-applications", json=payload)
    assert response.status_code == 422


def test_registration_requires_official_number_and_rejection_cannot_have_one(client):
    from app.business_registry_partnerships import PartnershipRegistrarDecision
    with pytest.raises(ValueError):
        PartnershipRegistrarDecision(decision="REGISTER", registrar_note="Registrar decision")
    with pytest.raises(ValueError):
        PartnershipRegistrarDecision(decision="REJECT", registrar_note="Registrar decision",
                                     official_registration_number="NOT-ALLOWED")


def test_wrong_jurisdiction_registrar_is_denied(client, monkeypatch):
    payload = application_payload()
    created = client.post("/api/v1/business-registry/balochistan/partnership-applications", json=payload).json()
    client.post(f"/api/v1/business-registry/balochistan/partnership-applications/{created['application_id']}/submit")
    monkeypatch.setattr(registry, "OIDC_REQUIRED", True)
    monkeypatch.setattr(registry, "verified_oidc", lambda authorization: {
        "sub": "sindh-reg", "roles": ["REGISTRAR"], "authority": "PROVINCIAL_REGISTRAR", "province": "SINDH"
    })
    denied = client.get("/api/v1/business-registry/balochistan/partnership-applications/registrar/queue",
                        headers={"Authorization": "Bearer sindh"})
    assert denied.status_code == 403


def test_applicant_cannot_read_another_applications_record(client, monkeypatch):
    monkeypatch.setattr(registry, "OIDC_REQUIRED", True)
    def verified(authorization):
        if authorization == "Bearer applicant-one":
            return {"sub": "applicant-001", "roles": ["CITIZEN"]}
        if authorization == "Bearer applicant-two":
            return {"sub": "applicant-002", "roles": ["CITIZEN"]}
        raise registry.HTTPException(status_code=401, detail="Invalid token.")
    monkeypatch.setattr(registry, "verified_oidc", verified)
    first = client.post("/api/v1/business-registry/balochistan/partnership-applications",
                        headers={"Authorization": "Bearer applicant-one"}, json=application_payload())
    assert first.status_code == 201
    app_id = first.json()["application_id"]
    own = client.get(f"/api/v1/business-registry/balochistan/partnership-applications/mine/{app_id}",
                     headers={"Authorization": "Bearer applicant-one"})
    other = client.get(f"/api/v1/business-registry/balochistan/partnership-applications/mine/{app_id}",
                       headers={"Authorization": "Bearer applicant-two"})
    assert own.status_code == 200
    assert other.status_code == 404


def test_registrar_correction_can_be_edited_and_resubmitted(client, monkeypatch):
    monkeypatch.setattr(registry, "OIDC_REQUIRED", True)
    def verified(authorization):
        if authorization == "Bearer applicant":
            return {"sub": "applicant-correction-001", "roles": ["BUSINESS_APPLICANT"]}
        if authorization == "Bearer registrar":
            return {"sub": "balochistan-registrar", "registrar_id": "BALOCHISTAN-REG-02",
                    "roles": ["REGISTRAR"], "authority": "PROVINCIAL_REGISTRAR", "province": "BALOCHISTAN"}
        raise registry.HTTPException(status_code=401, detail="Invalid token.")
    monkeypatch.setattr(registry, "verified_oidc", verified)
    applicant_headers = {"Authorization": "Bearer applicant"}
    registrar_headers = {"Authorization": "Bearer registrar"}
    created = client.post("/api/v1/business-registry/balochistan/partnership-applications",
                          headers=applicant_headers, json=application_payload())
    assert created.status_code == 201
    app_id = created.json()["application_id"]
    submitted = client.post(
        f"/api/v1/business-registry/balochistan/partnership-applications/{app_id}/submit",
        headers=applicant_headers)
    assert submitted.status_code == 200
    requested = client.post(
        f"/api/v1/business-registry/balochistan/partnership-applications/{app_id}/corrections",
        headers=registrar_headers, json={"note": "Please correct the synthetic evidence reference."})
    assert requested.status_code == 200
    edited = client.put(
        f"/api/v1/business-registry/balochistan/partnership-applications/mine/{app_id}",
        headers=applicant_headers, json=application_payload())
    assert edited.status_code == 200
    assert edited.json()["status"] == "DRAFT"
    resubmitted = client.post(
        f"/api/v1/business-registry/balochistan/partnership-applications/{app_id}/submit",
        headers=applicant_headers)
    assert resubmitted.status_code == 200
    assert resubmitted.json()["status"] == "SUBMITTED"


def test_applicant_portal_is_served_without_cache(client):
    response = client.get("/api/v1/business-registry/balochistan/partnership-applications/portal")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert response.headers["cache-control"] == "no-store"
    assert "Balochistan partnership registration" in response.text
    assert "synthetic" in response.text.lower()


def test_registrar_portal_is_served_and_queue_remains_authenticated(client, monkeypatch):
    page = client.get("/api/v1/business-registry/balochistan/partnership-applications/registrar-portal")
    assert page.status_code == 200
    assert "text/html" in page.headers["content-type"]
    assert page.headers["cache-control"] == "no-store"
    assert "Balochistan Registrar operations" in page.text
    assert "synthetic" in page.text.lower()

    monkeypatch.setattr(registry, "OIDC_REQUIRED", True)
    monkeypatch.setattr(registry, "verified_oidc", lambda authorization: (_ for _ in ()).throw(
        registry.HTTPException(status_code=401, detail="Invalid token.")))
    denied = client.get(
        "/api/v1/business-registry/balochistan/partnership-applications/registrar/queue",
        headers={"Authorization": "Bearer invalid"},
    )
    assert denied.status_code == 401


def test_registrar_audit_timeline_is_authority_scoped(client, monkeypatch):
    payload = application_payload()
    created = client.post("/api/v1/business-registry/balochistan/partnership-applications", json=payload)
    app_id = created.json()["application_id"]
    client.post(f"/api/v1/business-registry/balochistan/partnership-applications/{app_id}/submit")
    monkeypatch.setattr(registry, "OIDC_REQUIRED", True)
    monkeypatch.setattr(registry, "verified_oidc", lambda authorization: {
        "sub": "balochistan-auditor", "registrar_id": "BALOCHISTAN-AUD-01",
        "roles": ["AUDITOR"], "authority": "PROVINCIAL_REGISTRAR", "province": "BALOCHISTAN"
    })
    response = client.get(
        f"/api/v1/business-registry/balochistan/partnership-applications/registrar/{app_id}/events",
        headers={"Authorization": "Bearer auditor"},
    )
    assert response.status_code == 200
    assert [event["event_type"] for event in response.json()] == [
        "DRAFT_CREATED", "APPLICATION_SUBMITTED"
    ]
