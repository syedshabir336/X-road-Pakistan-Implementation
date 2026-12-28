import os
import tempfile

os.environ["POLICE_EXCHANGE_ALLOW_SYNTHETIC_DEMO"] = "true"
os.environ["POLICE_EXCHANGE_AGENCY"] = "FIA"
os.environ["POLICE_EXCHANGE_DATABASE_URL"] = "sqlite:///./police_exchange_test.db"

from fastapi.testclient import TestClient
from app import main


def setup_function():
    main.DATABASE = "sqlite:///./police_exchange_test.db"
    main.DEMO = True
    main.XROAD_CLIENT_AGENCY_MAP = {"NCCIA-CLIENT": "NCCIA", "FIA-LOCAL": "FIA"}
    with main.connect() as db:
        db.execute("DELETE FROM audit_events")
        db.execute("DELETE FROM disclosure_requests")
        db.execute("DELETE FROM fir_records")
        db.commit()
    main.add_synthetic_fir("FIA-SYN-2026-001", "FIA-SYN-STATION-01", "2026-01-10", "2026-01-08")


def headers(actor="demo-requesting-officer"):
    return {"X-Road-Client": "FIA-LOCAL" if actor == "demo-source-officer" else "NCCIA-CLIENT",
            "X-Road-Purpose": "RELATED_INVESTIGATION", "X-Demo-Actor": actor}


def payload():
    return {"requesting_officer_ref": "demo-requesting-officer", "agency_case_ref": "NCCIA-SYN-CASE-9",
            "issuing_agency": "FIA", "police_station_code": "FIA-SYN-STATION-01", "fir_year": 2026,
            "purpose": "RELATED_INVESTIGATION", "legal_authority_ref": "SYNTHETIC-AUTHORITY-REF-1",
            "requested_record_classes": ["FIR_METADATA", "INVESTIGATION_STATUS"],
            "requested_fields": ["fir_reference", "issuing_agency", "case_status", "party_reference"],
            "reason": "Synthetic test request for a specifically referenced inter-agency case."}


def test_request_requires_source_decision_and_returns_only_approved_fields():
    with TestClient(main.app) as client:
        response = client.post("/api/v1/police-records/firs/FIA-SYN-2026-001/disclosure-requests",
                               headers={**headers(), "Idempotency-Key": "synthetic-key-000001"}, json=payload())
        assert response.status_code == 202
        request_id = response.json()["request_id"]
        pending = client.get(f"/api/v1/police-records/disclosure-requests/{request_id}", headers=headers())
        assert pending.status_code == 200
        assert "disclosure" not in pending.json()

        decision = {"decision": "PARTIAL", "source_officer_ref": "demo-source-officer",
                    "reason": "Synthetic source review approves only the minimal metadata fields.",
                    "approved_fields": ["fir_reference", "issuing_agency"]}
        denied = client.post(f"/api/v1/police-records/disclosure-requests/{request_id}/decision",
                             headers=headers("demo-requesting-officer"), json=decision)
        assert denied.status_code == 403

        approved = client.post(f"/api/v1/police-records/disclosure-requests/{request_id}/decision",
                               headers=headers("demo-source-officer"), json=decision)
        assert approved.status_code == 200
        result = client.get(f"/api/v1/police-records/disclosure-requests/{request_id}", headers=headers())
        assert result.status_code == 200
        assert result.json()["disclosure"] == {"fir_reference": "FIA-SYN-2026-001", "issuing_agency": "FIA"}
        assert result.json()["legal_disclaimer"] == "AN_FIR_OR_ALLEGATION_IS_NOT_PROOF_OF_GUILT"


def test_unknown_fields_and_unapproved_fields_are_rejected():
    with TestClient(main.app) as client:
        bad = {**payload(), "person_search": True}
        response = client.post("/api/v1/police-records/firs/FIA-SYN-2026-001/disclosure-requests",
                               headers={**headers(), "Idempotency-Key": "synthetic-key-000002"}, json=bad)
        assert response.status_code == 422
        response = client.post("/api/v1/police-records/firs/FIA-SYN-2026-001/disclosure-requests",
                               headers={**headers(), "Idempotency-Key": "synthetic-key-000003"}, json=payload())
        request_id = response.json()["request_id"]
        decision = {"decision": "PARTIAL", "source_officer_ref": "demo-source-officer",
                    "reason": "Synthetic source review rejects fields outside the request scope.",
                    "approved_fields": ["court_disposition"]}
        response = client.post(f"/api/v1/police-records/disclosure-requests/{request_id}/decision",
                               headers=headers("demo-source-officer"), json=decision)
        assert response.status_code == 422


def test_audit_chain_links_events():
    with TestClient(main.app) as client:
        client.post("/api/v1/police-records/firs/FIA-SYN-2026-001/disclosure-requests",
                    headers={**headers(), "Idempotency-Key": "synthetic-key-000004"}, json=payload())
    with main.connect() as db:
        events = db.execute("SELECT previous_digest,digest FROM audit_events ORDER BY sequence").fetchall()
    assert len(events) == 1
    assert events[0]["previous_digest"] == "GENESIS"
    assert len(events[0]["digest"]) == 64

def test_source_review_queue_is_visible_only_to_source_disclosure_officer():
    with TestClient(main.app) as client:
        created = client.post(
            "/api/v1/police-records/firs/FIA-SYN-2026-001/disclosure-requests",
            headers={**headers(), "Idempotency-Key": "synthetic-key-queue01"},
            json=payload(),
        )
        assert created.status_code == 202
        queue = client.get("/api/v1/police-records/source-review-queue",
                           headers=headers("demo-source-officer"))
        assert queue.status_code == 200
        assert len(queue.json()["items"]) == 1
        item = queue.json()["items"][0]
        assert item["request_id"] == created.json()["request_id"]
        assert item["requested_fields"] == payload()["requested_fields"]
        assert item["requested_record_classes"] == payload()["requested_record_classes"]

        forbidden = client.get("/api/v1/police-records/source-review-queue", headers=headers())
        assert forbidden.status_code == 403


def test_review_dashboard_is_served():
    with TestClient(main.app) as client:
        response = client.get("/review")
        assert response.status_code == 200
        assert "Source-agency disclosure review" in response.text



def test_approved_disclosure_retrieval_is_audited():
    with TestClient(main.app) as client:
        created = client.post(
            "/api/v1/police-records/firs/FIA-SYN-2026-001/disclosure-requests",
            headers={**headers(), "Idempotency-Key": "synthetic-key-audit01"},
            json=payload(),
        )
        request_id = created.json()["request_id"]
        decision = {
            "decision": "PARTIAL",
            "source_officer_ref": "demo-source-officer",
            "reason": "Synthetic source review approves the minimal metadata fields.",
            "approved_fields": ["fir_reference", "issuing_agency"],
        }
        approved = client.post(
            f"/api/v1/police-records/disclosure-requests/{request_id}/decision",
            headers=headers("demo-source-officer"),
            json=decision,
        )
        assert approved.status_code == 200

        for _ in range(2):
            delivered = client.get(
                f"/api/v1/police-records/disclosure-requests/{request_id}",
                headers=headers(),
            )
            assert delivered.status_code == 200
            assert set(delivered.json()["disclosure"]) == {"fir_reference", "issuing_agency"}

    with main.connect() as db:
        events = db.execute(
            "SELECT action,actor,field_scope FROM audit_events WHERE request_id=? ORDER BY sequence",
            (request_id,),
        ).fetchall()
    retrievals = [event for event in events if event["action"] == "APPROVED_DISCLOSURE_RETRIEVED"]
    assert len(retrievals) == 2
    assert all(event["actor"] == "demo-requesting-officer" for event in retrievals)
    assert all(json.loads(event["field_scope"]) == ["fir_reference", "issuing_agency"] for event in retrievals)
