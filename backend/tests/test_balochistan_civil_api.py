from fastapi.testclient import TestClient

from app.balochistan_civil_main import app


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
        created = client.post("/api/v1/balochistan/civil-registrations", json=_payload())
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
            result = client.post(url, json={"action": action, "actor": "Demo Registrar"})
            assert result.status_code == 200
            assert result.json()["status"] == expected

        assert result.json()["certificate_number"].startswith("BA-DEMO-BRC-")
        history = client.get(
            f"/api/v1/balochistan/civil-registrations/{record['registration_id']}/history"
        )
        assert history.status_code == 200
        assert len(history.json()) == 4


def test_unknown_local_government_office_is_rejected():
    data = _payload()
    data["local_government_code"] = "LG-NOT-REGISTERED"
    with TestClient(app) as client:
        response = client.post("/api/v1/balochistan/civil-registrations", json=data)
        assert response.status_code == 422


def test_registration_uses_directory_office_details():
    data = _payload()
    with TestClient(app) as client:
        response = client.post("/api/v1/balochistan/civil-registrations", json=data)
        assert response.status_code == 201
        record = response.json()
        assert record["local_government_name"] == "Quetta Municipal Corporation (Demo)"
        assert record["district_code"] == "BA-SYN-QTA"
        assert record["tehsil_or_town"] == "Quetta (Demo)"


def test_marriage_requires_both_parties():
    data = _payload("MARRIAGE")
    data["mother_or_bride_name"] = None
    with TestClient(app) as client:
        response = client.post("/api/v1/balochistan/civil-registrations", json=data)
        assert response.status_code == 422


def test_death_registration_and_invalid_transition():
    data = _payload("DEATH")
    with TestClient(app) as client:
        created = client.post("/api/v1/balochistan/civil-registrations", json=data)
        assert created.status_code == 201
        record = created.json()
        url = f"/api/v1/balochistan/civil-registrations/{record['registration_id']}/workflow"
        invalid = client.post(url, json={"action": "ISSUE_CERTIFICATE", "actor": "Demo Registrar"})
        assert invalid.status_code == 409


def test_registration_filters_by_event_type():
    with TestClient(app) as client:
        response = client.get(
            "/api/v1/balochistan/civil-registrations", params={"event_type": "MARRIAGE"}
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
