import json

import pytest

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
        "provincial-admin": {"subject": "provincial-admin", "roles": ["PROVINCIAL_ADMIN", "SYSTEM_ADMINISTRATOR"], **hash_password("provincial-demo-password")},
        "registrar-quetta": {"subject": "registrar-quetta", "roles": ["REGISTRAR"], "office_code": "LG-DEMO-QTA", **hash_password("registrar-demo-password")},
        "auditor-quetta": {"subject": "auditor-quetta", "roles": ["AUDITOR"], "office_code": "LG-DEMO-QTA", **hash_password("auditor-demo-password")},
        "district-admin-gwadar": {"subject": "district-admin-other", "roles": ["DISTRICT_ADMIN"], "district_code": "BA-SYN-GWD", **hash_password("district-demo-password")},
    }


def login(client, username, password):
    response = client.post("/auth/token", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    assert response.json()["token_type"] == "bearer"
    return response.json()["access_token"]


def setup_auth(monkeypatch):
    monkeypatch.setenv("BALOCHISTAN_CIVIL_AUTH_SECRET", "test-only-secret-at-least-32-bytes-long")
    monkeypatch.setenv("BALOCHISTAN_CIVIL_REQUIRE_XROAD_CLIENT", "false")
    monkeypatch.setenv("BALOCHISTAN_CIVIL_BOOTSTRAP_USERS", json.dumps(configured_users()))


def make_test_client(monkeypatch):
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    monkeypatch.setattr(civil, "engine", engine)
    monkeypatch.setattr(civil, "SessionLocal", sessionmaker(bind=engine, autoflush=False, autocommit=False))
    setup_auth(monkeypatch)
    BalochistanCivilBase.metadata.create_all(bind=engine)
    client = TestClient(civil.app)
    client.__enter__()
    return client, engine


def close_client(client, engine):
    client.__exit__(None, None, None)
    engine.dispose()


def test_civil_registration_api_contract_and_workflow(monkeypatch):
    client, engine = make_test_client(monkeypatch)
    try:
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
        close_client(client, engine)


def test_database_backed_roles_and_immediate_account_deactivation(monkeypatch):
    client, engine = make_test_client(monkeypatch)
    try:
        admin = login(client, "provincial-admin", "provincial-demo-password")
        token = login(client, "registrar-quetta", "registrar-demo-password")
        whoami = client.get("/api/v1/admin/me", headers=auth(token))
        assert whoami.status_code == 200 and whoami.json()["roles"] == ["REGISTRAR"]

        users = client.get("/api/v1/admin/users", headers=auth(admin))
        assert users.status_code == 200 and len(users.json()) == 4
        registrar = next(item for item in users.json() if item["username"] == "registrar-quetta")
        updated = client.put(f"/api/v1/admin/users/{registrar['user_id']}/roles",
            headers=auth(admin), json={"roles": ["REGISTRAR", "AUDITOR"]})
        assert updated.status_code == 200 and set(updated.json()["roles"]) == {"REGISTRAR", "AUDITOR"}
        # Roles are read from the database on each request, not trusted from stale token claims.
        assert set(client.get("/api/v1/admin/me", headers=auth(token)).json()["roles"]) == {"REGISTRAR", "AUDITOR"}

        disabled = client.patch(f"/api/v1/admin/users/{registrar['user_id']}/status",
            headers=auth(admin), json={"is_active": False})
        assert disabled.status_code == 200 and disabled.json()["is_active"] is False
        assert client.get("/api/v1/admin/me", headers=auth(token)).status_code == 401
        assert client.post("/api/v1/admin/users", headers=auth(token), json={}).status_code == 401
    finally:
        close_client(client, engine)


def test_user_creation_and_role_changes_require_consistent_jurisdiction(monkeypatch):
    client, engine = make_test_client(monkeypatch)
    try:
        admin = login(client, "provincial-admin", "provincial-demo-password")
        headers = auth(admin)
        base = {
            "username": "new-registrar",
            "subject": "new-registrar",
            "password": "new-registrar-strong-password",
        }
        missing_office = client.post("/api/v1/admin/users", headers=headers,
            json={**base, "roles": ["REGISTRAR"]})
        assert missing_office.status_code == 422

        missing_district = client.post("/api/v1/admin/users", headers=headers,
            json={**base, "username": "new-district-admin", "subject": "new-district-admin",
                  "roles": ["DISTRICT_ADMIN"]})
        assert missing_district.status_code == 422

        unknown_office = client.post("/api/v1/admin/users", headers=headers,
            json={**base, "office_code": "NOT-AN-OFFICE", "roles": ["REGISTRAR"]})
        assert unknown_office.status_code == 422

        conflicting_scope = client.post("/api/v1/admin/users", headers=headers,
            json={**base, "district_code": "BA-SYN-GWD", "office_code": "LG-DEMO-QTA",
                  "roles": ["REGISTRAR"]})
        assert conflicting_scope.status_code == 422

        created = client.post("/api/v1/admin/users", headers=headers,
            json={**base, "office_code": "LG-DEMO-QTA", "roles": ["REGISTRAR"]})
        assert created.status_code == 201
        assert created.json()["district_code"] == "BA-SYN-QTA"
        assert created.json()["office_code"] == "LG-DEMO-QTA"

        changed = client.put(f"/api/v1/admin/users/{created.json()['user_id']}/roles",
            headers=headers, json={"roles": ["DISTRICT_ADMIN"]})
        assert changed.status_code == 200
        assert changed.json()["district_code"] == "BA-SYN-QTA"
    finally:
        close_client(client, engine)


def test_role_scoped_api_key_is_one_time_and_revocable(monkeypatch):
    client, engine = make_test_client(monkeypatch)
    try:
        admin = login(client, "provincial-admin", "provincial-demo-password")
        created = client.post("/api/v1/admin/api-keys", headers=auth(admin),
            json={"name": "registration automation", "roles": ["REGISTRATION_OFFICER"]})
        assert created.status_code == 201
        key_data = created.json()
        key_header = {"Authorization": f"X-Road-ApiKey token={key_data['key']}"}
        assert client.get("/api/v1/admin/me", headers=key_header).status_code == 200
        assert client.get("/api/v1/admin/users", headers=key_header).status_code == 403
        listed = client.get("/api/v1/admin/api-keys", headers=auth(admin))
        assert listed.status_code == 200
        assert listed.json()[0]["api_key_id"] == key_data["api_key_id"]
        assert "key" not in listed.json()[0]
        changed = client.put(f"/api/v1/admin/api-keys/{key_data['api_key_id']}/roles",
            headers=auth(admin), json={"roles": ["OBSERVER"]})
        assert changed.status_code == 200 and changed.json()["roles"] == ["OBSERVER"]
        assert client.get("/api/v1/admin/me", headers=key_header).json()["roles"] == ["OBSERVER"]
        audit = client.get("/api/v1/admin/security-audit", headers=auth(admin))
        assert audit.status_code == 200
        assert any(event["event_type"] == "API_KEY_ROLES_CHANGED" for event in audit.json())
        revoked = client.delete(f"/api/v1/admin/api-keys/{key_data['api_key_id']}", headers=auth(admin))
        assert revoked.status_code == 200
        assert client.get("/api/v1/admin/me", headers=key_header).status_code == 401
    finally:
        close_client(client, engine)


def test_api_key_management_is_denied_to_non_admin(monkeypatch):
    client, engine = make_test_client(monkeypatch)
    try:
        registrar = login(client, "registrar-quetta", "registrar-demo-password")
        response = client.post("/api/v1/admin/api-keys", headers=auth(registrar),
            json={"name": "not allowed", "roles": ["OBSERVER"]})
        assert response.status_code == 403
    finally:
        close_client(client, engine)


def test_login_rejects_bad_password_and_tampered_tokens(monkeypatch):
    client, engine = make_test_client(monkeypatch)
    try:
        bad = client.post("/auth/token", json={"username": "registrar-quetta", "password": "incorrect-password"})
        assert bad.status_code == 401
        token = login(client, "registrar-quetta", "registrar-demo-password")
        body, signature = token.split(".", 1)
        tampered = body + "." + ("A" if signature[0] != "A" else "B") + signature[1:]
        assert verify_access_token(tampered) is None
    finally:
        close_client(client, engine)


def test_expired_access_token_is_rejected(monkeypatch):
    monkeypatch.setenv("BALOCHISTAN_CIVIL_AUTH_SECRET", "test-only-secret-at-least-32-bytes-long")
    token = issue_access_token({"subject": "registrar", "role": "REGISTRAR"}, ttl_seconds=60, now=1)
    assert verify_access_token(token, now=61) is None


def test_xroad_consumer_allowlist_is_enforced(monkeypatch):
    client, engine = make_test_client(monkeypatch)
    try:
        token = login(client, "provincial-admin", "provincial-demo-password")
        monkeypatch.setenv("BALOCHISTAN_CIVIL_REQUIRE_XROAD_CLIENT", "true")
        monkeypatch.setenv(
            "BALOCHISTAN_CIVIL_XROAD_ALLOWED_CLIENTS",
            "TEST/GOV/PK-DEMO-FEDERAL/IDENTITY-PORTAL",
        )
        assert client.get("/api/v1/balochistan/local-government-offices").status_code == 403
        allowed = {"X-Road-Client": "TEST/GOV/PK-DEMO-FEDERAL/IDENTITY-PORTAL"}
        denied = {"X-Road-Client": "TEST/GOV/PK-DEMO-UNKNOWN/UNREGISTERED"}
        assert client.get("/api/v1/balochistan/local-government-offices", headers=allowed).status_code == 200
        assert client.get("/api/v1/balochistan/local-government-offices", headers=denied).status_code == 403
        assert client.get("/api/v1/admin/me", headers=auth(token)).status_code == 403
        assert client.get("/api/v1/admin/me", headers={**auth(token), **allowed}).status_code == 200
        assert client.get("/api/v1/admin/me", headers={**auth(token), **denied}).status_code == 403
    finally:
        close_client(client, engine)


def test_xroad_openapi_declares_consumer_identity_and_bearer_security(monkeypatch):
    client, engine = make_test_client(monkeypatch)
    try:
        spec = client.get("/xroad/openapi.json")
        assert spec.status_code == 200
        document = spec.json()
        directory = document["paths"]["/api/v1/balochistan/local-government-offices"]["get"]
        submit = document["paths"]["/api/v1/balochistan/civil-registrations"]["post"]
        assert any(
            parameter["name"] == "X-Road-Client" and parameter["required"] is True
            for parameter in directory["parameters"]
        )
        assert directory["security"] == []
        assert submit["security"] == [{"BearerAuth": []}]
        assert document["components"]["securitySchemes"]["BearerAuth"]["scheme"] == "bearer"
    finally:
        close_client(client, engine)


def test_xroad_identity_is_required_by_default(monkeypatch):
    client, engine = make_test_client(monkeypatch)
    try:
        monkeypatch.delenv("BALOCHISTAN_CIVIL_REQUIRE_XROAD_CLIENT", raising=False)
        monkeypatch.delenv("BALOCHISTAN_CIVIL_XROAD_ALLOWED_CLIENTS", raising=False)
        assert client.get("/api/v1/balochistan/local-government-offices").status_code == 403
        assert client.get(
            "/api/v1/balochistan/local-government-offices",
            headers={"X-Road-Client": "TEST/GOV/PK-DEMO-FEDERAL/IDENTITY-PORTAL"},
        ).status_code == 403
    finally:
        close_client(client, engine)



def test_bootstrap_users_validate_and_normalize_jurisdiction(monkeypatch):
    client, engine = make_test_client(monkeypatch)
    try:
        response = client.get("/api/v1/admin/users", headers=auth(login(
            client, "provincial-admin", "provincial-demo-password"
        )))
        assert response.status_code == 200
        registrar = next(item for item in response.json() if item["username"] == "registrar-quetta")
        assert registrar["district_code"] == "BA-SYN-QTA"
        assert registrar["office_code"] == "LG-DEMO-QTA"
    finally:
        close_client(client, engine)


def test_bootstrap_rejects_invalid_office_assignment(monkeypatch):
    monkeypatch.setenv("BALOCHISTAN_CIVIL_AUTH_SECRET", "test-only-secret-at-least-32-bytes-long")
    monkeypatch.setenv("BALOCHISTAN_CIVIL_BOOTSTRAP_USERS", json.dumps({
        "bad-registrar": {
            "subject": "bad-registrar", "roles": ["REGISTRAR"],
            "office_code": "NOT-AN-OFFICE", **hash_password("bad-registrar-demo-password"),
        }
    }))
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    monkeypatch.setattr(civil, "engine", engine)
    monkeypatch.setattr(civil, "SessionLocal", sessionmaker(bind=engine, autoflush=False, autocommit=False))
    BalochistanCivilBase.metadata.create_all(bind=engine)
    with pytest.raises(RuntimeError, match="invalid jurisdiction"):
        with TestClient(civil.app):
            pass
    engine.dispose()


def test_login_is_throttled_and_success_clears_failures(monkeypatch):
    monkeypatch.setenv("BALOCHISTAN_CIVIL_LOGIN_MAX_FAILURES", "2")
    monkeypatch.setenv("BALOCHISTAN_CIVIL_LOGIN_LOCKOUT_SECONDS", "60")
    client, engine = make_test_client(monkeypatch)
    try:
        first = client.post("/auth/token", json={"username": "registrar-quetta", "password": "wrong-password"})
        second = client.post("/auth/token", json={"username": "registrar-quetta", "password": "wrong-password"})
        assert first.status_code == 401
        assert second.status_code == 429 and int(second.headers["Retry-After"]) > 0
        assert client.post("/auth/token", json={"username": "registrar-quetta", "password": "registrar-demo-password"}).status_code == 429
    finally:
        close_client(client, engine)


def test_login_throttle_persists_in_database_and_success_clears_it(monkeypatch):
    monkeypatch.setenv("BALOCHISTAN_CIVIL_LOGIN_MAX_FAILURES", "3")
    client, engine = make_test_client(monkeypatch)
    try:
        bad = client.post("/auth/token", json={"username": "registrar-quetta", "password": "wrong-password"})
        assert bad.status_code == 401
        with civil.SessionLocal() as db:
            row = db.get(civil.CivilLoginThrottle, "registrar-quetta")
            assert row is not None and row.failure_count == 1
        good = client.post("/auth/token", json={"username": "registrar-quetta", "password": "registrar-demo-password"})
        assert good.status_code == 200
        with civil.SessionLocal() as db:
            assert db.get(civil.CivilLoginThrottle, "registrar-quetta") is None
    finally:
        close_client(client, engine)


def test_login_throttle_covers_unknown_usernames(monkeypatch):
    monkeypatch.setenv("BALOCHISTAN_CIVIL_LOGIN_MAX_FAILURES", "1")
    client, engine = make_test_client(monkeypatch)
    try:
        response = client.post("/auth/token", json={"username": "not-a-real-user", "password": "wrong-password"})
        assert response.status_code == 429
        assert client.post("/auth/token", json={"username": "not-a-real-user", "password": "wrong-password"}).status_code == 429
    finally:
        close_client(client, engine)
