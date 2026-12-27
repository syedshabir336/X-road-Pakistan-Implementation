import json
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import Base, Student, app, db_session
from app import scholarships


TOKENS = {
    "hec": {"actor_id": "hec-scholarship-test", "role": "HEC_OFFICER"},
    "student": {"actor_id": "student-scholarship-test", "role": "STUDENT", "student_ref": "SYN-STU-SCHOLAR-1"},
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
    with testing_session() as db:
        db.add(Student(student_ref="SYN-STU-SCHOLAR-1", identity_subject_ref="SYN-SUBJECT-SCHOLAR-1",
                       display_name="Synthetic Scholarship Applicant", date_of_birth="2005-01-01"))
        db.commit()
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


def headers(token):
    return {"Authorization": f"Bearer {token}"}


def make_announcement(client, **overrides):
    payload = {
        "title": "Synthetic District Scholarship",
        "description": "Scholarship for eligible students from selected districts.",
        "eligibility_summary": "Applicants must hold a valid provincial Local certificate.",
        "closes_at": (datetime.now(timezone.utc) + timedelta(days=30)).isoformat(),
        "eligible_provinces": ["BALOCHISTAN"],
        "eligible_district_codes": ["BA-DIST-QUETTA"],
        "accepted_certificate_types": ["LOCAL"],
    }
    payload.update(overrides)
    created = client.post("/api/v1/education/hec/scholarships", headers=headers("hec"), json=payload)
    assert created.status_code == 201, created.text
    return created.json()


def test_hec_can_create_and_publish_geographically_scoped_scholarship(client):
    draft = make_announcement(client)
    assert draft["status"] == "DRAFT"
    assert draft["eligible_provinces"] == ["BALOCHISTAN"]
    assert draft["eligible_district_codes"] == ["BA-DIST-QUETTA"]
    published = client.post(f"/api/v1/education/hec/scholarships/{draft['scholarship_id']}/publish", headers=headers("hec"))
    assert published.status_code == 200
    assert published.json()["status"] == "PUBLISHED"
    visible = client.get("/api/v1/education/hec/scholarships", headers=headers("student"))
    assert len(visible.json()) == 1


def test_student_application_uses_provincial_authority_district_not_user_input(client, monkeypatch):
    draft = make_announcement(client)
    client.post(f"/api/v1/education/hec/scholarships/{draft['scholarship_id']}/publish", headers=headers("hec"))
    monkeypatch.setattr(scholarships, "_verify_with_province", lambda province, payload, identity_subject_ref: {
        "verified": True, "status": "VALID", "province": "BALOCHISTAN",
        "district_code": "BA-DIST-QUETTA", "certificate_type": "LOCAL",
        "verification_reference": "SYN-PROVINCIAL-VERIFY-1",
    })
    application = client.post(
        f"/api/v1/education/hec/scholarships/{draft['scholarship_id']}/applications",
        headers=headers("student"),
        json={"certificate_type": "LOCAL", "certificate_number": "SYN-LOCAL-0001",
              "issuing_province": "BALOCHISTAN",
              "consent": True, "consent_reference": "SYN-CONSENT-REF-0001"},
    )
    assert application.status_code == 201, application.text
    result = application.json()
    assert result["eligibility_status"] == "ELIGIBLE"
    assert result["verified_district_code"] == "BA-DIST-QUETTA"
    assert "certificate_number" not in result
    duplicate = client.post(
        f"/api/v1/education/hec/scholarships/{draft['scholarship_id']}/applications",
        headers=headers("student"),
        json={"certificate_type": "LOCAL", "certificate_number": "SYN-LOCAL-0001",
              "issuing_province": "BALOCHISTAN", "consent": True,
              "consent_reference": "SYN-CONSENT-REF-0001"},
    )
    assert duplicate.status_code == 409
    mine = client.get("/api/v1/education/hec/scholarships/applications/mine", headers=headers("student"))
    assert len(mine.json()) == 1


def test_out_of_scope_district_is_ineligible_and_no_consent_is_rejected(client, monkeypatch):
    draft = make_announcement(client)
    client.post(f"/api/v1/education/hec/scholarships/{draft['scholarship_id']}/publish", headers=headers("hec"))
    monkeypatch.setattr(scholarships, "_verify_with_province", lambda province, payload, identity_subject_ref: {
        "verified": True, "status": "VALID", "province": "BALOCHISTAN",
        "district_code": "BA-DIST-GWADAR", "certificate_type": "LOCAL",
    })
    body = {"certificate_type": "LOCAL", "certificate_number": "SYN-LOCAL-0002",
            "issuing_province": "BALOCHISTAN",
            "consent": False, "consent_reference": "SYN-CONSENT-REF-0002"}
    denied = client.post(f"/api/v1/education/hec/scholarships/{draft['scholarship_id']}/applications",
                         headers=headers("student"), json=body)
    assert denied.status_code == 422
    body["consent"] = True
    eligible_check = client.post(f"/api/v1/education/hec/scholarships/{draft['scholarship_id']}/applications",
                                 headers=headers("student"), json=body)
    assert eligible_check.status_code == 201
    assert eligible_check.json()["eligibility_status"] == "INELIGIBLE"


def test_domicile_not_accepted_when_announcement_requires_local(client):
    draft = make_announcement(client)
    client.post(f"/api/v1/education/hec/scholarships/{draft['scholarship_id']}/publish", headers=headers("hec"))
    response = client.post(f"/api/v1/education/hec/scholarships/{draft['scholarship_id']}/applications",
        headers=headers("student"), json={"certificate_type": "DOMICILE", "certificate_number": "SYN-DOM-0001",
        "issuing_province": "BALOCHISTAN", "consent": True,
        "consent_reference": "SYN-CONSENT-REF-0003"})
    assert response.status_code == 422
