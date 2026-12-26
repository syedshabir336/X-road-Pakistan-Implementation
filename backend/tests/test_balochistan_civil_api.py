import os
os.environ.setdefault("BALOCHISTAN_CIVIL_DEMO_USERS", '{"test-prov":{"subject":"Test Provincial Admin","role":"PROVINCIAL_ADMIN"},"test-reg":{"subject":"Demo Registrar","role":"REGISTRAR","office_code":"LG-DEMO-QTA"},"test-audit":{"subject":"Demo Auditor","role":"AUDITOR","office_code":"LG-DEMO-QTA"},"test-district":{"subject":"District Admin","role":"DISTRICT_ADMIN","district_code":"BA-SYN-GWD"}}')

from fastapi.testclient import TestClient

from app.balochistan_civil_main import app

AUTH = {"Authorization": "Bearer test-prov"}
REG = {"Authorization": "Bearer test-reg"}
AUDIT = {"Authorization": "Bearer test-audit"}
DISTRICT = {"Authorization": "Bearer test-district"}


def _payload(event_type="BIRTH"):
    data = {
        "event_type": event_type,
        "local_government_code": "LG-DEMO-QTA",
        "event_date": "2025-01-15",
        "event_place": "Demo Civil Hospital",
        "subject_name": "Amina Demo",
        "father_or_groom_name": "Imran Demo",
        "mother_or_bride_name": "Sara Demo",
        "applicant_name": "Imran Demo",
        "applicant_relationship": "Father",
        "supporting_reference": "DEMO-DOC-001",
    }
    return data


def test_birth_registration_and_workflow():
    with TestClient(app) as client:
        created = client.post("/api/v1/balochistan/civil-registrations", json=_payload(), headers=AUTH)
        assert created.status_code == 201
        record = created.json()
        assert record["event_type"] == "BIRTH"
        assert record["status"] == "SUBMITTED"
        assert record["data_classification"] == "SYNTHETIC"

        url = f"/api/v1/balochistan/civil-registrations/{record['registration_id']}/workflow"
        for action, expected in [
            ("START_REVIEW", "UNDER_REVIEW"),
            ("APPROVE", "APPROVED"),
            ("ISSUE_CERTIFICATE", "CERTIFICATE_ISSUED"),
        ]:
            result = client.post(url, json={"action": action, "actor": "Demo Registrar"}, headers=AUTH)
            assert result.status_code == 200
            assert result.json()["status"] == expected

        assert result.json()["certificate_number"].startswith("BA-DEMO-BRC-")
        history = client.get(
            f"/api/v1/balochistan/civil-registrations/{record['registration_id']}/history", headers=AUTH
        )
        assert history.status_code == 200
        assert len(history.json()) == 4


def test_unknown_local_government_office_is_rejected():
    data = _payload()
    data["local_government_code"] = "LG-NOT-REGISTERED"
    with TestClient(app) as client:
        response = client.post("/api/v1/balochistan/civil-registrations", json=data, headers=AUTH)
        assert response.status_code == 422


def test_registration_uses_directory_office_details():
    data = _payload()
    with TestClient(app) as client:
        response = client.post("/api/v1/balochistan/civil-registrations", json=data, headers=AUTH)
        assert response.status_code == 201
        record = response.json()
        assert record["local_government_name"] == "Quetta Municipal Corporation (Demo)"
        assert record["district_code"] == "BA-SYN-QTA"
        assert record["tehsil_or_town"] == "Quetta (Demo)"


def test_marriage_requires_both_parties():
    data = _payload("MARRIAGE")
    data["mother_or_bride_name"] = None
    with TestClient(app) as client:
        response = client.post("/api/v1/balochistan/civil-registrations", json=data, headers=AUTH)
        assert response.status_code == 422


def test_death_registration_and_invalid_transition():
    data = _payload("DEATH")
    with TestClient(app) as client:
        created = client.post("/api/v1/balochistan/civil-registrations", json=data, headers=AUTH)
        assert created.status_code == 201
        record = created.json()
        url = f"/api/v1/balochistan/civil-registrations/{record['registration_id']}/workflow"
        invalid = client.post(url, json={"action": "ISSUE_CERTIFICATE", "actor": "Demo Registrar"}, headers=AUTH)
        assert invalid.status_code == 409


def test_registration_filters_by_event_type():
    with TestClient(app) as client:
        response = client.get(
            "/api/v1/balochistan/civil-registrations", params={"event_type": "MARRIAGE"}, headers=AUTH
        )
        assert response.status_code == 200
        assert all(row["event_type"] == "MARRIAGE" for row in response.json())


def test_civil_openapi_descriptor():
    with TestClient(app) as client:
        spec = client.get("/xroad/openapi.json").json()
        assert spec["openapi"] == "3.0.3"
        assert "/api/v1/balochistan/civil-registrations" in spec["paths"]


def test_local_government_office_hierarchy_is_demo_labelled():
    with TestClient(app) as client:
        response = client.get("/api/v1/balochistan/local-government-offices")
        assert response.status_code == 200
        offices = response.json()
        assert {office["office_type"] for office in offices} == {
            "MUNICIPAL_CORPORATION", "MUNICIPAL_COMMITTEE",
            "TOWN_COMMITTEE", "DISTRICT_COUNCIL",
        }
        assert all(office["is_demo"] for office in offices)
        assert all(office["data_classification"] == "SYNTHETIC" for office in offices)



def test_protected_routes_require_authentication():
    with TestClient(app) as client:
        response = client.get("/api/v1/balochistan/civil-registrations")
        assert response.status_code == 401


def test_auditor_cannot_submit_registration():
    with TestClient(app) as client:
        response = client.post("/api/v1/balochistan/civil-registrations", json=_payload(), headers=AUDIT)
        assert response.status_code == 403


def test_registrar_scope_allows_assigned_office_and_denies_another():
    with TestClient(app) as client:
        quetta = client.post("/api/v1/balochistan/civil-registrations", json=_payload(), headers=AUTH)
        assert quetta.status_code == 201
        allowed = client.get("/api/v1/balochistan/civil-registrations/" + quetta.json()["registration_id"], headers=REG)
        assert allowed.status_code == 200
        gwadar_payload = _payload()
        gwadar_payload["local_government_code"] = "LG-DEMO-GWD"
        gwadar = client.post("/api/v1/balochistan/civil-registrations", json=gwadar_payload, headers=AUTH)
        assert gwadar.status_code == 201
        denied = client.get("/api/v1/balochistan/civil-registrations/" + gwadar.json()["registration_id"], headers=REG)
        assert denied.status_code == 403


def test_district_admin_cannot_access_record_outside_assigned_district():
    with TestClient(app) as client:
        quetta = client.post("/api/v1/balochistan/civil-registrations", json=_payload(), headers=AUTH)
        assert quetta.status_code == 201
        denied = client.get("/api/v1/balochistan/civil-registrations/" + quetta.json()["registration_id"], headers=DISTRICT)
        assert denied.status_code == 403


def test_auditor_cannot_change_workflow():
    with TestClient(app) as client:
        created = client.post("/api/v1/balochistan/civil-registrations", json=_payload(), headers=AUTH)
        assert created.status_code == 201
        url = "/api/v1/balochistan/civil-registrations/" + created.json()["registration_id"] + "/workflow"
        denied = client.post(url, json={"action": "START_REVIEW"}, headers=AUDIT)
        assert denied.status_code == 403
