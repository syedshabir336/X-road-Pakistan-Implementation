import json

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import balochistan_civil_main as civil
from app.balochistan_civil_auth import hash_password, issue_access_token, verify_access_token
from app.balochistan_civil_models import BalochistanCivilBase


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def birth_payload(**overrides):
    payload = {
        "event_type": "BIRTH", "local_government_code": "LG-DEMO-QTA",
        "event_date": "2024-05-10", "event_place": "Quetta (Demo)",
        "subject_name": "Synthetic Child", "mother_or_bride_name": "Synthetic Parent",
        "applicant_name": "Synthetic Applicant", "applicant_relationship": "PARENT",
    }
    payload.update(overrides)
    return payload


def configured_users():
    return {
        "provincial-admin": {"subject": "provincial-admin", "role": "PROVINCIAL_ADMIN", **hash_password("provincial-demo-password")},
        "registrar-quetta": {"subject": "registrar-quetta", "role": "REGISTRAR", "office_code": "LG-DEMO-QTA", **hash_password("registrar-demo-password")},
        "auditor-quetta": {"subject": "auditor-quetta", "role": "AUDITOR", "office_code": "LG-DEMO-QTA", **hash_password("auditor-demo-password")},
        "district-admin-gwadar": {"subject": "district-admin-other", "role": "DISTRICT_ADMIN", "district_code": "BA-SYN-GWD", **hash_password("district-demo-password")},
    }


def login(client, username, password):
    response = client.post("/auth/token", json={"username": username, "password": password})
    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    return response.json()["access_token"]


def setup_auth(monkeypatch):
    monkeypatch.setenv("BALOCHISTAN_CIVIL_AUTH_SECRET", "test-only-secret-at-least-32-bytes-long")
    monkeypatch.setenv("BALOCHISTAN_CIVIL_DEMO_USERS", json.dumps(configured_users()))


def test_civil_registration_api_contract_and_workflow(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    monkeypatch.setattr(civil, "engine", engine)
    monkeypatch.setattr(civil, "SessionLocal", sessionmaker(bind=engine, autoflush=False, autocommit=False))
    setup_auth(monkeypatch)
    try:
        BalochistanCivilBase.metadata.create_all(bind=engine)
        with TestClient(civil.app) as client:
            registrar = login(client, "registrar-quetta", "registrar-demo-password")
            provincial = login(client, "provincial-admin", "provincial-demo-password")
            auditor = login(client, "auditor-quetta", "auditor-demo-password")
            other_district = login(client, "district-admin-gwadar", "district-demo-password")

            offices = client.get("/api/v1/balochistan/local-government-offices")
            assert offices.status_code == 200 and offices.json()
            assert all(x["data_classification"] == "SYNTHETIC" for x in offices.json())
            assert client.post("/api/v1/balochistan/civil-registrations", json=birth_payload()).status_code == 401
            assert client.post("/api/v1/balochistan/civil-registrations", headers=auth("not-a-token"), json=birth_payload()).status_code == 401
            assert client.post("/api/v1/balochistan/civil-registrations", headers=auth(auditor), json=birth_payload()).status_code == 403
            assert client.post("/api/v1/balochistan/civil-registrations", headers=auth(other_district), json=birth_payload()).status_code == 403
            assert client.post("/api/v1/balochistan/civil-registrations", headers=auth(registrar), json=birth_payload(local_government_code="UNKNOWN")).status_code == 422

            created = client.post("/api/v1/balochistan/civil-registrations", headers=auth(registrar), json=birth_payload())
            assert created.status_code == 201
            record = created.json()
            assert record["status"] == "SUBMITTED" and record["data_classification"] == "SYNTHETIC"
            record_id = record["registration_id"]

            started = client.post(f"/api/v1/balochistan/civil-registrations/{record_id}/workflow",
                headers=auth(registrar), json={"action": "START_REVIEW", "actor": "forged-actor"})
            assert started.status_code == 200 and started.json()["status"] == "UNDER_REVIEW"
            approved = client.post(f"/api/v1/balochistan/civil-registrations/{record_id}/workflow",
                headers=auth(provincial), json={"action": "APPROVE"})
            assert approved.status_code == 200 and approved.json()["status"] == "APPROVED"
            issued = client.post(f"/api/v1/balochistan/civil-registrations/{record_id}/workflow",
                headers=auth(provincial), json={"action": "ISSUE_CERTIFICATE"})
            assert issued.status_code == 200 and issued.json()["status"] == "CERTIFICATE_ISSUED"
            assert issued.json()["certificate_number"].startswith("BA-DEMO-BRC-")

            history = client.get(f"/api/v1/balochistan/civil-registrations/{record_id}/history", headers=auth(provincial))
            assert history.status_code == 200
            assert [x["new_status"] for x in history.json()] == ["SUBMITTED", "UNDER_REVIEW", "APPROVED", "CERTIFICATE_ISSUED"]
            assert history.json()[1]["actor"] == "registrar-quetta"
            assert history.json()[1]["actor"] != "forged-actor"
            invalid = client.post(f"/api/v1/balochistan/civil-registrations/{record_id}/workflow",
                headers=auth(provincial), json={"action": "ISSUE_CERTIFICATE"})
            assert invalid.status_code == 409
    finally:
        engine.dispose()


def test_login_rejects_bad_password_and_tampered_tokens(monkeypatch):
    from fastapi import HTTPException
    from app.balochistan_civil_schemas import CivilAuthLogin

    setup_auth(monkeypatch)
    try:
        civil.login(CivilAuthLogin(username="registrar-quetta", password="incorrect-password"))
        assert False, "Invalid password must not issue a token"
    except HTTPException as exc:
        assert exc.status_code == 401
    token = issue_access_token(configured_users()["registrar-quetta"])
    body, signature = token.split(".", 1)
    tampered = body + "." + ("A" if signature[0] != "A" else "B") + signature[1:]
    assert verify_access_token(tampered) is None


def test_expired_access_token_is_rejected(monkeypatch):
    monkeypatch.setenv("BALOCHISTAN_CIVIL_AUTH_SECRET", "test-only-secret-at-least-32-bytes-long")
    token = issue_access_token({"subject": "registrar", "role": "REGISTRAR"}, ttl_seconds=60, now=1)
    assert verify_access_token(token, now=61) is None
