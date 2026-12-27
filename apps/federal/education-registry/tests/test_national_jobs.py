import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import Base, app, db_session
from app import national_jobs

TOKENS = {
    "admin": {"actor_id": "job-admin-1", "role": "NATIONAL_ADMIN"},
    "employer": {"actor_id": "job-employer-1", "role": "JOB_EMPLOYER"},
    "private": {"actor_id": "job-private-1", "role": "JOB_EMPLOYER"},
    "citizen": {"actor_id": "job-citizen-1", "role": "CITIZEN", "identity_subject_ref": "SYN-CITIZEN-SUBJECT-1"},
    "citizen_without_ref": {"actor_id": "job-citizen-no-ref", "role": "CITIZEN"},
}


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("EDUCATION_API_KEYS", json.dumps(TOKENS))
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    testing_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(engine)

    def override_db():
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[db_session] = override_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


def h(token):
    return {"Authorization": f"Bearer {token}"}


def test_citizen_identity_requires_pseudonymous_xroad_subject_reference(client):
    response = client.get("/api/v1/national-jobs/session", headers=h("citizen_without_ref"))
    assert response.status_code == 403


def setup_employer(client):
    submitted = client.post("/api/v1/national-jobs/employers/onboarding", headers=h("employer"), json={
        "legal_name": "Synthetic Federal Authority", "employer_type": "STATUTORY_BODY",
        "parent_ministry": "Synthetic Ministry", "registration_reference": "SYN-EST-001",
        "official_domain": "example.gov.pk",
    })
    assert submitted.status_code == 201, submitted.text
    employer_id = submitted.json()["employer_id"]
    approved = client.post(f"/api/v1/national-jobs/admin/employers/{employer_id}/decision",
                           headers=h("admin"), json={"decision": "APPROVE", "reason": "Synthetic test approval"})
    assert approved.status_code == 200, approved.text
    return employer_id


def setup_job(client):
    setup_employer(client)
    draft = client.post("/api/v1/national-jobs/jobs", headers=h("employer"), json={
        "title": "Assistant Director — Synthetic Vacancy",
        "employment_type": "REGULAR", "pay_scale": "BS-17", "number_of_posts": 5,
        "description": "Synthetic vacancy for testing the National Jobs Portal workflow.",
        "minimum_qualification": "16 years education", "experience_requirement": "As prescribed",
        "location_text": "Islamabad", "location_province": "ISLAMABAD", "location_district_code": "",
        "quota_rules": [
            {"quota_type": "OPEN_MERIT", "seats": 3},
            {"quota_type": "PROVINCE", "seats": 2, "province": "BALOCHISTAN"},
        ],
        "closes_at": (datetime.now(timezone.utc) + timedelta(days=20)).isoformat(),
    })
    assert draft.status_code == 201, draft.text
    published = client.post(f"/api/v1/national-jobs/jobs/{draft.json()['job_id']}/publish", headers=h("employer"))
    assert published.status_code == 200, published.text
    return draft.json()["job_id"]


def test_employer_onboarding_admin_approval_and_vacancy_publication(client):
    job_id = setup_job(client)
    listed = client.get("/api/v1/national-jobs/jobs")
    assert listed.status_code == 200
    assert any(row["job_id"] == job_id for row in listed.json())


def test_private_company_requires_admin_switch_and_individual_approval(client):
    payload = {"legal_name": "Synthetic Private Limited", "employer_type": "PRIVATE_COMPANY",
               "registration_reference": "SYN-SECP-001"}
    blocked = client.post("/api/v1/national-jobs/employers/onboarding", headers=h("private"), json=payload)
    assert blocked.status_code == 403
    enabled = client.put("/api/v1/national-jobs/admin/settings/private-employers", headers=h("admin"),
                         json={"enabled": True})
    assert enabled.status_code == 200
    submitted = client.post("/api/v1/national-jobs/employers/onboarding", headers=h("private"), json=payload)
    assert submitted.status_code == 201
    employer_id = submitted.json()["employer_id"]
    decision = client.post(f"/api/v1/national-jobs/admin/employers/{employer_id}/decision",
                           headers=h("admin"), json={"decision": "APPROVE", "reason": "Verified synthetic registration"})
    assert decision.status_code == 200
    assert decision.json()["status"] == "APPROVED"


def test_citizen_xroad_identity_applies_and_verifies_education_with_both_authorities_in_one_consent(client, monkeypatch):
    job_id = setup_job(client)
    applied = client.post(f"/api/v1/national-jobs/jobs/{job_id}/applications", headers=h("citizen"), json={})
    assert applied.status_code == 201, applied.text
    application_id = applied.json()["application_id"]
    no_consent = client.post(f"/api/v1/national-jobs/applications/{application_id}/verify-education",
                             headers=h("citizen"), json={"consent": False, "consent_reference": "SYN-CONSENT-001"})
    assert no_consent.status_code == 422
    calls = []
    def verify(authority, identity_subject_ref, credential_refs, consent_reference):
        assert identity_subject_ref == "SYN-CITIZEN-SUBJECT-1"
        calls.append(authority)
        return {"verified": True, "status": "VERIFIED", "credentials": [
            {"qualification_level": "HSSC", "qualification_title": "Synthetic Intermediate"}
        ]}
    monkeypatch.setattr(national_jobs, "_provider_call", verify)
    verified = client.post(f"/api/v1/national-jobs/applications/{application_id}/verify-education",
                           headers=h("citizen"), json={"consent": True, "consent_reference": "SYN-CONSENT-002",
                                                        "credential_refs": ["SYN-CRED-001"]})
    assert verified.status_code == 200, verified.text
    assert verified.json()["education_verification_status"] == "VERIFIED"
    assert set(calls) == {"IBCC", "HEC"}
    assert verified.json()["ibcc"]["credentials"][0]["qualification_level"] == "HSSC"


def test_quota_rules_require_district_code_and_match_total_posts(client):
    setup_employer(client)
    bad = client.post("/api/v1/national-jobs/jobs", headers=h("employer"), json={
        "title": "District quota vacancy", "number_of_posts": 2,
        "description": "Synthetic test vacancy with an invalid district quota rule.",
        "quota_rules": [{"quota_type": "DISTRICT", "seats": 1, "province": "SINDH"}],
        "closes_at": (datetime.now(timezone.utc) + timedelta(days=20)).isoformat(),
    })
    assert bad.status_code == 422


def test_citizen_cannot_review_employer_vacancy_applications(client):
    job_id = setup_job(client)
    other = client.post("/api/v1/national-jobs/jobs/" + job_id + "/applications", headers=h("citizen"), json={})
    assert other.status_code == 201
    # Citizen role cannot access employer application records.
    denied = client.get(f"/api/v1/national-jobs/jobs/{job_id}/applications", headers=h("citizen"))
    assert denied.status_code == 403


def test_non_applicable_authority_is_not_treated_as_verification_failure_for_citizen(client, monkeypatch):
    job_id = setup_job(client)
    applied = client.post(f"/api/v1/national-jobs/jobs/{job_id}/applications", headers=h("citizen"), json={})
    application_id = applied.json()["application_id"]
    def verify(authority, identity_subject_ref, credential_refs, consent_reference):
        assert identity_subject_ref == "SYN-CITIZEN-SUBJECT-1"
        if authority == "IBCC":
            return {"verified": False, "status": "NOT_IN_REMIT", "credentials": []}
        return {"verified": True, "status": "VERIFIED", "credentials": [
            {"qualification_level": "BS", "qualification_title": "Synthetic Bachelor's Degree"}
        ]}
    monkeypatch.setattr(national_jobs, "_provider_call", verify)
    result = client.post(f"/api/v1/national-jobs/applications/{application_id}/verify-education",
                         headers=h("citizen"), json={"consent": True, "consent_reference": "SYN-CONSENT-003"})
    assert result.status_code == 200
    assert result.json()["education_verification_status"] == "VERIFIED"
