import uuid

from fastapi.testclient import TestClient

from app.main import app


def test_centre_enrolment_requires_separation_of_duties_and_creates_synthetic_identity(monkeypatch):
    officer_key = "test-officer-" + uuid.uuid4().hex
    supervisor_key = "test-supervisor-" + uuid.uuid4().hex
    admin_key = "test-admin-" + uuid.uuid4().hex
    monkeypatch.setenv("NADRA_CENTRE_API_KEYS", __import__("json").dumps({
        officer_key: {"staff_id": "OFFICER-TEST", "centre_id": "CENTRE-TEST", "roles": ["ENROLMENT_OFFICER"]},
        supervisor_key: {"staff_id": "SUPERVISOR-TEST", "centre_id": "CENTRE-TEST", "roles": ["CENTRE_SUPERVISOR"]},
        admin_key: {"staff_id": "ADMIN-TEST", "centre_id": "CENTRE-ADMIN", "roles": ["NADRA_ADMIN"]},
    }))
    with TestClient(app) as client:
        cnic = f"00000-{uuid.uuid4().int % 10000000:07d}-8"
        payload = {
            "cnic": cnic,
            "full_name": "Synthetic Test Citizen",
            "date_of_birth": "1990-01-02",
            "gender": "OTHER",
            "province": "Sindh",
            "district": "Karachi",
            "tehsil": "Karachi",
            "present_address": "1 Synthetic Test Street",
            "permanent_address": "2 Synthetic Test Street",
        }
        headers = {"Authorization": f"Bearer {officer_key}"}
        created = client.post("/api/v1/centres/enrolments", json=payload, headers=headers)
        assert created.status_code == 201
        application = created.json()
        assert application["status"] == "PENDING"
        assert application["citizen_id"] is None

        own_approval = client.post(
            f"/api/v1/centres/enrolments/{application['application_id']}/decision",
            json={"decision": "APPROVE", "reason": "Not permitted"},
            headers=headers,
        )
        assert own_approval.status_code == 403

        supervisor_headers = {"Authorization": f"Bearer {supervisor_key}"}
        approved = client.post(
            f"/api/v1/centres/enrolments/{application['application_id']}/decision",
            json={"decision": "APPROVE", "reason": "Synthetic documents reviewed"},
            headers=supervisor_headers,
        )
        assert approved.status_code == 200
        citizen_id = approved.json()["citizen_id"]
        assert approved.json()["status"] == "APPROVED"
        assert citizen_id.startswith("PK-SYN-")

        citizen = client.get(f"/api/v1/citizens/{citizen_id}", headers={"Authorization": f"Bearer {admin_key}"})
        assert citizen.status_code == 200
        assert citizen.json()["cnic"] == cnic
        assert citizen.json()["data_classification"] == "SYNTHETIC"

        audit = client.get(
            f"/api/v1/centres/enrolments/{application['application_id']}/audit",
            headers=supervisor_headers,
        )
        assert audit.status_code == 200
        assert [event["event_type"] for event in audit.json()] == ["SUBMITTED", "IDENTITY_CREATED"]


def test_centre_enrolment_is_unavailable_without_staff_key_configuration(monkeypatch):
    monkeypatch.delenv("NADRA_CENTRE_API_KEYS", raising=False)
    with TestClient(app) as client:
        response = client.get("/api/v1/centres/enrolments")
        assert response.status_code == 503
