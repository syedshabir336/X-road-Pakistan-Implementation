import uuid

from fastapi.testclient import TestClient

from app.main import app


def test_citizen_activation_login_profile_and_logout(monkeypatch):
    import json
    officer_key = "officer-" + uuid.uuid4().hex
    supervisor_key = "supervisor-" + uuid.uuid4().hex
    monkeypatch.setenv("NADRA_CENTRE_API_KEYS", json.dumps({
        officer_key: {"staff_id": "OFFICER-AUTH", "centre_id": "CENTRE-AUTH", "roles": ["ENROLMENT_OFFICER"]},
        supervisor_key: {"staff_id": "SUPERVISOR-AUTH", "centre_id": "CENTRE-AUTH", "roles": ["CENTRE_SUPERVISOR"]},
    }))
    with TestClient(app) as client:
        enrolment = client.post("/api/v1/centres/enrolments", json={
            "cnic": f"00000-{uuid.uuid4().int % 10000000:07d}-7",
            "full_name": "Synthetic Account Holder", "date_of_birth": "1992-03-04",
            "gender": "OTHER", "province": "Sindh", "district": "Karachi", "tehsil": "Karachi",
            "present_address": "3 Synthetic Account Road", "permanent_address": "4 Synthetic Account Road",
        }, headers={"Authorization": "Bearer " + officer_key})
        assert enrolment.status_code == 201
        application_id = enrolment.json()["application_id"]
        supervisor_headers = {"Authorization": "Bearer " + supervisor_key}
        approved = client.post(f"/api/v1/centres/enrolments/{application_id}/decision",
            json={"decision": "APPROVE", "reason": "Synthetic review complete"}, headers=supervisor_headers)
        assert approved.status_code == 200
        citizen_id = approved.json()["citizen_id"]
        assert client.get("/api/v1/citizens/me").status_code == 401
        issued = client.post(f"/api/v1/centres/enrolments/{application_id}/activation-code", headers=supervisor_headers)
        assert issued.status_code == 200
        code = issued.json()["activation_code"]
        password = "Synthetic-Demo-Password-42!"
        activated = client.post("/api/v1/citizen-accounts/activate", json={
            "citizen_id": citizen_id, "activation_code": code, "password": password})
        assert activated.status_code == 200
        token = activated.json()["access_token"]
        headers = {"Authorization": "Bearer " + token}
        profile = client.get("/api/v1/citizens/me", headers=headers)
        assert profile.status_code == 200
        assert profile.json()["citizen_id"] == citizen_id
        assert "cnic" not in profile.json()
        reused = client.post("/api/v1/citizen-accounts/activate", json={
            "citizen_id": citizen_id, "activation_code": code, "password": password})
        assert reused.status_code == 409
        assert client.post("/api/v1/citizen-accounts/logout", headers=headers).status_code == 200
        assert client.get("/api/v1/citizens/me", headers=headers).status_code == 401
        login = client.post("/api/v1/citizen-accounts/login", json={"citizen_id": citizen_id, "password": password})
        assert login.status_code == 200
        assert client.get("/api/v1/citizens/me", headers={
            "Authorization": "Bearer " + login.json()["access_token"]}).status_code == 200
