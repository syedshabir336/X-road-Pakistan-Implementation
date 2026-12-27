import importlib.util
import tempfile
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[5]

def load_service(monkeypatch, service):
    app_path = ROOT / "apps" / "provincial" / "balochistan" / service / "app" / "main.py"
    monkeypatch.setenv("DB_PATH", str(Path(tempfile.gettempdir()) / (uuid.uuid4().hex + ".sqlite3")) )
    monkeypatch.setenv("AGENCY_TOKEN", "test-agency-token")
    spec = importlib.util.spec_from_file_location("service_" + service.split("/")[-1].replace("-", "_"), app_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.app

def test_court_filing_is_only_a_sandbox_receipt(monkeypatch):
    app = load_service(monkeypatch, "court-efiling")
    with TestClient(app) as client:
        created = client.post("/api/v1/filings", json={
            "court": "Demo District Court", "case_category": "Civil", "filing_type": "Suit",
            "district": "Quetta", "party_reference": "SYNTH-PARTY-001",
            "document_manifest": ["SYNTH-DOC-001"], "declaration": True
        })
        assert created.status_code == 201
        ref = created.json()["reference"]
        submitted = client.post(f"/api/v1/filings/{ref}/submit")
        assert submitted.status_code == 200
        assert "no case institution" in submitted.json()["notice"]

def test_bar_council_directory_marks_records_non_authoritative(monkeypatch):
    app = load_service(monkeypatch, "bar-council")
    with TestClient(app) as client:
        created = client.post("/api/v1/enrolments", json={
            "full_name": "Demo Advocate", "district": "Quetta", "bar_association": "Demo Bar",
            "law_degree_reference": "SYNTH-DEGREE-1", "applicant_reference": "SYNTH-APPLICANT-1"
        })
        assert created.status_code == 201
        ref = created.json()["reference"]
        decided = client.post(f"/api/v1/enrolments/{ref}/decision?decision=ENROLLED&enrolment_number=DEMO-001",
                              headers={"X-Agency-Token": "test-agency-token"})
        assert decided.status_code == 200
        directory = client.get("/api/v1/directory")
        assert directory.status_code == 200
        assert directory.json()["records"][0]["standing"] == "ENROLLED_IN_SANDBOX"
        assert "not an authoritative" in directory.json()["notice"].lower()

def test_land_title_mutation_approval_is_disabled(monkeypatch):
    app = load_service(monkeypatch, "land-transfer")
    with TestClient(app) as client:
        created = client.post("/api/v1/transfers", json={
            "district": "Quetta", "tehsil": "Quetta", "mouza": "Demo Mouza",
            "parcel_reference": "SYNTH-PARCEL-1", "deed_reference": "SYNTH-DEED-1",
            "seller_reference": "SYNTH-SELLER-1", "buyer_reference": "SYNTH-BUYER-1"
        })
        assert created.status_code == 201
        ref = created.json()["reference"]
        decision = client.post(f"/api/v1/transfers/{ref}/decision?decision=APPROVED_FOR_MUTATION",
                               headers={"X-Agency-Token": "test-agency-token"})
        assert decision.status_code == 409
        assert "disabled" in decision.json()["detail"].lower()

def test_vehicle_transfer_cannot_bypass_biometric_gate(monkeypatch):
    app = load_service(monkeypatch, "vehicle-transfer")
    with TestClient(app) as client:
        created = client.post("/api/v1/transfers", json={
            "registration_reference": "SYNTH-REG-1", "chassis_reference": "SYNTH-CHASSIS-1",
            "seller_reference": "SYNTH-SELLER-1", "buyer_reference": "SYNTH-BUYER-1"
        })
        assert created.status_code == 201
        ref = created.json()["reference"]
        decision = client.post(f"/api/v1/transfers/{ref}/review?decision=APPROVED",
                               headers={"X-Agency-Token": "test-agency-token"})
        assert decision.status_code == 409
        assert "biometric" in decision.json()["detail"].lower()

def test_citizen_portals_render_forms_and_disclaimers(monkeypatch):
    for service, marker in [
        ("court-efiling", "filing"),
        ("bar-council", "enrolment"),
        ("land-transfer", "parcel_reference"),
        ("vehicle-transfer", "registration_reference"),
    ]:
        app = load_service(monkeypatch, service)
        with TestClient(app) as client:
            response = client.get("/")
            assert response.status_code == 200
            assert "<form" in response.text
            assert marker in response.text
            assert "synthetic" in response.text.lower()

def test_public_status_lookup_does_not_expose_submitted_payload(monkeypatch):
    app = load_service(monkeypatch, "court-efiling")
    with TestClient(app) as client:
        created = client.post("/api/v1/filings", json={
            "court": "Demo Court", "case_category": "Civil", "filing_type": "Suit",
            "district": "Quetta", "party_reference": "SYNTH-PARTY-002",
            "document_manifest": ["SYNTH-DOC-002"], "declaration": True
        })
        ref = created.json()["reference"]
        status = client.get(f"/api/v1/filings/{ref}")
        assert status.status_code == 200
        assert "application" not in status.json()
        assert "party_reference" not in status.json()
