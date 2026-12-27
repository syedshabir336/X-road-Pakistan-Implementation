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

def test_council_can_suspend_restore_renew_and_audit_register(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", str(tmp_path / "lifecycle-test.sqlite3"))
    monkeypatch.setattr(main, "STAFF_TOKEN", "test-council-secret")
    main.init_db()
    client = TestClient(main.app)
    payload = {"full_name":"Test Practitioner","email":"doctor-lifecycle@example.test","qualification":"MBBS","institution":"Recognised Medical College","graduation_year":2024,"category":"MEDICAL","registration_pathway":"FULL_LOCAL","practitioner_type":"MEDICAL","nre_neb_status":"PASSED","house_job_completed":True,"evidence_refs":["QUAL-REF-001"]}
    created = client.post("/api/v1/applications", json=payload)
    assert created.status_code == 201
    app_id = created.json()["application_id"]
    headers = {"X-Council-Token":"test-council-secret"}
    # Council-only endpoints reject requests without the council token.
    assert client.get("/api/v1/staff/applications").status_code == 401
    assert client.post(f"/api/v1/staff/applications/{app_id}/review-notes",
        json={"outcome":"OTHER","note":"Unauthenticated access attempt"}).status_code == 401
    assert client.get(f"/api/v1/staff/applications/{app_id}/audit").status_code == 401
    assert client.post(f"/api/v1/staff/applications/{app_id}/decision",
        json={"decision":"APPROVE","note":"Unauthenticated decision attempt"}).status_code == 401
    approved = client.post(f"/api/v1/staff/applications/{app_id}/decision", headers=headers,
        json={"decision":"APPROVE","note":"Synthetic lifecycle test approval"})
    assert approved.status_code == 200
    reg_no = approved.json()["registration_no"]
    action_url = f"/api/v1/staff/register/{reg_no}/status"
    # Lifecycle and audit routes also require council authentication.
    assert client.post(action_url, params={"status":"SUSPENDED"}, json={"reason":"Unauthenticated status attempt"}).status_code == 401
    assert client.post(f"/api/v1/staff/register/{reg_no}/renew", json={"reason":"Unauthenticated renewal","valid_until":"2030-12-31"}).status_code == 401
    assert client.get(f"/api/v1/staff/register/{reg_no}/audit").status_code == 401
    suspended = client.post(action_url, params={"status":"SUSPENDED"}, headers=headers,
        json={"reason":"Synthetic test suspension"})
    assert suspended.status_code == 200
    assert client.get(f"/api/v1/register/verify/{reg_no}").json()["record"]["status"] == "SUSPENDED"
    restored = client.post(action_url, params={"status":"ACTIVE"}, headers=headers,
        json={"reason":"Synthetic test restoration after review"})
    assert restored.status_code == 200
    renewed = client.post(f"/api/v1/staff/register/{reg_no}/renew", headers=headers,
        json={"reason":"Synthetic renewal test","valid_until":"2030-12-31"})
    assert renewed.status_code == 200
    audit = client.get(f"/api/v1/staff/register/{reg_no}/audit", headers=headers)
    assert audit.status_code == 200
    actions = [event["action"] for event in audit.json()["events"]]
    assert "REGISTER_SUSPENDED" in actions
    assert "REGISTER_ACTIVE" in actions
    assert "REGISTER_RENEWED" in actions
    cancelled = client.post(action_url, params={"status":"CANCELLED"}, headers=headers,
        json={"reason":"Synthetic test cancellation"})
    assert cancelled.status_code == 200
    blocked = client.post(action_url, params={"status":"ACTIVE"}, headers=headers,
        json={"reason":"Attempt to reactivate cancelled record"})
    assert blocked.status_code == 409

def test_expired_registration_is_not_publicly_active(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", str(tmp_path / "expired.sqlite3"))
    monkeypatch.setattr(main, "STAFF_TOKEN", "test-council-secret")
    main.init_db()
    client = TestClient(main.app)
    payload = {"full_name":"Expired Test Practitioner","email":"expired@example.test","qualification":"MBBS","institution":"Recognised Medical College","graduation_year":2020,"category":"MEDICAL","registration_pathway":"FULL_LOCAL","practitioner_type":"MEDICAL","nre_neb_status":"PASSED","house_job_completed":True}
    created = client.post("/api/v1/applications", json=payload)
    app_id = created.json()["application_id"]
    approved = client.post(f"/api/v1/staff/applications/{app_id}/decision", headers={"X-Council-Token":"test-council-secret"}, json={"decision":"APPROVE","note":"Synthetic expired-record test","valid_until":"2000-01-01"})
    reg_no = approved.json()["registration_no"]
    assert client.get(f"/api/v1/register/verify/{reg_no}").json()["record"]["status"] == "EXPIRED"
    assert client.get("/api/v1/register", params={"q":"Expired Test Practitioner"}).json()["count"] == 0

def test_review_notes_are_audited_without_approving_application(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DB_PATH", str(tmp_path / "review-notes.sqlite3"))
    monkeypatch.setattr(main, "STAFF_TOKEN", "test-council-secret")
    main.init_db()
    client = TestClient(main.app)
    payload = {"full_name":"Review Test Practitioner","email":"review@example.test","qualification":"MBBS","institution":"Recognised Medical College","graduation_year":2024,"category":"MEDICAL","registration_pathway":"FULL_LOCAL","practitioner_type":"MEDICAL","nre_neb_status":"PASSED","house_job_completed":True}
    created = client.post("/api/v1/applications", json=payload)
    app_id = created.json()["application_id"]
    headers = {"X-Council-Token":"test-council-secret"}
    note = client.post(f"/api/v1/staff/applications/{app_id}/review-notes", headers=headers,
        json={"outcome":"QUALIFICATION_CHECK_REQUIRED","note":"Synthetic evidence requires verification","evidence_ref":"SYNTHETIC-REF-01"})
    assert note.status_code == 201
    assert note.json()["application_status"] == "SUBMITTED"
    assert client.get(f"/api/v1/applications/{app_id}", params={"email":"review@example.test"}).json()["status"] == "SUBMITTED"
    queue = client.get("/api/v1/staff/applications", params={"status":"SUBMITTED"}, headers=headers)
    assert queue.status_code == 200 and any(item["id"] == app_id for item in queue.json()["applications"])
    assert queue.json()["total"] == 1
    page = client.get("/api/v1/staff/applications", params={"status":"SUBMITTED","limit":1,"offset":0}, headers=headers)
    assert page.status_code == 200 and page.json()["limit"] == 1 and page.json()["offset"] == 0
    assert len(page.json()["applications"]) == 1
    assert client.get("/api/v1/staff/applications", params={"limit":101}, headers=headers).status_code == 422
    assert client.get("/api/v1/staff/applications", params={"offset":-1}, headers=headers).status_code == 422
    audit = client.get(f"/api/v1/staff/applications/{app_id}/audit", headers=headers)
    assert audit.status_code == 200
    assert any(event["action"] == "APPLICATION_REVIEW_NOTE" for event in audit.json()["events"])
