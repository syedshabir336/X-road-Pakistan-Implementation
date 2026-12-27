import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from app import main

def test_practitioner_application_and_council_approval(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", str(tmp_path / "pmdc-test.sqlite3"))
    monkeypatch.setattr(main, "STAFF_TOKEN", "test-council-secret")
    main.init_db()
    client = TestClient(main.app)
    payload = {
        "full_name": "Test Practitioner",
        "email": "doctor@example.test",
        "qualification": "MBBS",
        "institution": "Recognised Medical College",
        "graduation_year": 2024,
        "category": "MEDICAL",
        "registration_pathway": "PROVISIONAL_LOCAL",
        "practitioner_type": "MEDICAL",
        "nre_neb_status": "PENDING",
        "house_job_completed": False,
        "evidence_refs": ["QUAL-REF-001"],
    }
    response = client.post("/api/v1/applications", json=payload)
    assert response.status_code == 201
    app_id = response.json()["application_id"]
    assert client.get(f"/api/v1/applications/{app_id}", params={"email":"doctor@example.test"}).json()["status"] == "SUBMITTED"
    assert client.get("/api/v1/staff/applications").status_code == 401
    decision = client.post(f"/api/v1/staff/applications/{app_id}/decision",
        headers={"X-Council-Token":"test-council-secret"},
        json={"decision":"APPROVE","note":"Synthetic test approval","valid_until":"2030-01-01"})
    assert decision.status_code == 200
    reg_no = decision.json()["registration_no"]
    assert client.get(f"/api/v1/register/verify/{reg_no}").json()["record"]["status"] == "ACTIVE"
    assert client.get("/api/v1/register", params={"q":"Test Practitioner"}).json()["count"] == 1

def test_rejects_mismatched_medical_dental_category(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", str(tmp_path / "pmdc-mismatch.sqlite3"))
    main.init_db()
    client = TestClient(main.app)
    payload = {
        "full_name": "Test Practitioner",
        "email": "doctor@example.test",
        "qualification": "MBBS",
        "institution": "Recognised Medical College",
        "graduation_year": 2024,
        "category": "MEDICAL",
        "registration_pathway": "PROVISIONAL_LOCAL",
        "practitioner_type": "DENTAL",
        "nre_neb_status": "PENDING",
        "house_job_completed": False,
        "evidence_refs": [],
    }
    response = client.post("/api/v1/applications", json=payload)
    assert response.status_code == 422
    assert "must match" in response.json()["detail"]
