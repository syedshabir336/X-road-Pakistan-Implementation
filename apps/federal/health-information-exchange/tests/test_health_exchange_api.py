import json
from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from app import health_exchange_main as api

@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "EXCHANGE_DB", str(tmp_path / "exchange.db"))
    monkeypatch.setattr(api, "PROVIDER_DB", str(tmp_path / "provider.db"))
    monkeypatch.setenv("HEALTH_PROVIDER_API_KEYS", json.dumps({"hospital-secret":"hospital-demo-001","lahore-hospital-secret":"hospital-demo-002"}))
    monkeypatch.setenv("HEALTH_PATIENT_TOKENS", json.dumps({"patient-secret":"demo-patient-0001","other-secret":"demo-patient-0002"}))
    monkeypatch.setenv("HEALTH_CLINICIAN_TOKENS", json.dumps({"doctor-secret":{"actor_id":"doctor-demo-1","organization_id":"hospital-demo-001","roles":["CLINICIAN"]},"lahore-doctor-secret":{"actor_id":"doctor-demo-2","organization_id":"hospital-demo-002","roles":["CLINICIAN"]}}))
    monkeypatch.setenv("HEALTH_PHARMACY_TOKENS", json.dumps({"pharmacy-secret":"pharmacy-demo-001"}))
    with TestClient(api.app) as c:
        yield c

def add_record(c, rid="condition-1"):
    return c.post("/api/v1/providers/hospital-demo-001/patients/demo-patient-0001/records",
        headers={"X-Provider-Key":"hospital-secret"},
        json={"resource":{"resourceType":"Condition","id":rid,"subject":{"reference":"Patient/demo-patient-0001"},"code":{"text":"Synthetic test condition"}}})

def test_provider_upload_and_patient_retrieval_are_federated(client):
    response=add_record(client)
    assert response.status_code==201
    body=client.get("/api/v1/patients/demo-patient-0001/records",headers={"Authorization":"Bearer patient-secret"})
    assert body.status_code==200
    assert body.json()["record_count"]==1
    assert body.json()["records"][0]["resource"]["resourceType"]=="Condition"
    assert body.json()["coverage_note"].startswith("Only records from connected")

def test_provider_authentication_and_synthetic_identifier_are_required(client):
    url="/api/v1/providers/hospital-demo-001/patients/demo-patient-0001/records"
    resource={"resource":{"resourceType":"Condition","id":"c1","subject":{"reference":"Patient/demo-patient-0001"}}}
    assert client.post(url,json=resource).status_code==401
    assert client.post(url,headers={"X-Provider-Key":"hospital-secret"},json=resource).status_code==201
    bad=client.post("/api/v1/providers/hospital-demo-001/patients/real-cnic-123/records",
        headers={"X-Provider-Key":"hospital-secret"},json={"resource":{"resourceType":"Condition","id":"c2","subject":{"reference":"Patient/another-demo-patient"}}})
    assert bad.status_code==422

def test_patient_cannot_read_another_patient_record(client):
    assert client.get("/api/v1/patients/demo-patient-0001/records",headers={"Authorization":"Bearer other-secret"}).status_code==403

def test_clinician_requires_scoped_consent_and_revocation_blocks_access(client):
    add_record(client)
    doctor={"Authorization":"Bearer doctor-secret"}
    url="/api/v1/clinicians/patients/demo-patient-0001/records"
    assert client.get(url,headers=doctor).status_code==403
    consent=client.post("/api/v1/patients/demo-patient-0001/consents",
        headers={"Authorization":"Bearer patient-secret"},
        json={"organization_id":"hospital-demo-001","resource_types":["Condition"],
              "expires_at":(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()})
    assert consent.status_code==201
    assert client.get(url,headers=doctor).json()["record_count"]==1
    dashboard=client.get("/api/v1/patients/demo-patient-0001/consents",headers={"Authorization":"Bearer patient-secret"})
    assert dashboard.status_code==200 and dashboard.json()["consents"][0]["status"]=="ACTIVE"
    assert client.get("/api/v1/patients/demo-patient-0001/consents",headers={"Authorization":"Bearer other-secret"}).status_code==403
    cid=consent.json()["consent_id"]
    revoked=client.post(f"/api/v1/patients/demo-patient-0001/consents/{cid}/revoke",
        headers={"Authorization":"Bearer patient-secret"})
    assert revoked.status_code==200
    dashboard=client.get("/api/v1/patients/demo-patient-0001/consents",headers={"Authorization":"Bearer patient-secret"})
    assert dashboard.json()["consents"][0]["status"]=="REVOKED"
    assert client.get(url,headers=doctor).status_code==403

def test_consent_cannot_be_granted_for_another_patient(client):
    response=client.post("/api/v1/patients/demo-patient-0001/consents",
        headers={"Authorization":"Bearer other-secret"},
        json={"organization_id":"hospital-demo-001","resource_types":["Condition"],
              "expires_at":(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()})
    assert response.status_code==403

def test_prescription_verify_and_single_dispense_lifecycle(client):
    doctor={"Authorization":"Bearer doctor-secret"}
    created=client.post("/api/v1/providers/hospital-demo-001/prescriptions",headers=doctor,json={
        "patient_key":"demo-patient-0001","medication_label":"Synthetic demo medication",
        "dosage_text":"Demonstration only; no treatment instructions.",
        "valid_until":(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()})
    assert created.status_code==201
    rx=created.json()["prescription_id"]
    assert created.json()["signature_status"]=="UNSIGNED_DEMO"
    pharmacy={"Authorization":"Bearer pharmacy-secret"}
    assert client.get(f"/api/v1/pharmacies/prescriptions/{rx}/verify",headers=pharmacy).json()["valid"] is True
    dispensed=client.post(f"/api/v1/pharmacies/prescriptions/{rx}/dispense",headers=pharmacy,
        json={"idempotency_key":"demo-dispense-key-0001"})
    assert dispensed.status_code==200
    assert client.get(f"/api/v1/pharmacies/prescriptions/{rx}/verify",headers=pharmacy).json()["valid"] is False
    assert client.post(f"/api/v1/pharmacies/prescriptions/{rx}/dispense",headers=pharmacy,
        json={"idempotency_key":"demo-dispense-key-0002"}).status_code==409

def test_access_history_is_visible_only_to_patient(client):
    add_record(client)
    h={"Authorization":"Bearer patient-secret"}
    assert client.get("/api/v1/patients/demo-patient-0001/access-history",headers=h).status_code==200
    assert client.get("/api/v1/patients/demo-patient-0001/access-history",
        headers={"Authorization":"Bearer other-secret"}).status_code==403


def test_provider_cannot_attach_resource_to_a_different_patient(client):
    response=client.post("/api/v1/providers/hospital-demo-001/patients/demo-patient-0001/records",
        headers={"X-Provider-Key":"hospital-secret"},
        json={"resource":{"resourceType":"Condition","id":"wrong-subject",
              "subject":{"reference":"Patient/demo-patient-0002"}}})
    assert response.status_code==422

    
def test_cross_hospital_patient_timeline_and_consent_allows_treating_hospital_to_retrieve_prior_records(client):
    # Karachi hospital contributes the patient's earlier encounter.
    karachi = client.post(
        "/api/v1/providers/hospital-demo-001/patients/demo-patient-0001/records",
        headers={"X-Provider-Key": "hospital-secret"},
        json={"resource": {
            "resourceType": "Encounter", "id": "karachi-visit-001",
            "subject": {"reference": "Patient/demo-patient-0001"},
            "status": "finished", "class": {"code": "AMB"},
            "type": [{"text": "Synthetic outpatient visit"}]
        }}
    )
    assert karachi.status_code == 201

    # Lahore hospital adds a later observation to its own provider-side store.
    lahore = client.post(
        "/api/v1/providers/hospital-demo-002/patients/demo-patient-0001/records",
        headers={"X-Provider-Key": "lahore-hospital-secret"},
        json={"resource": {
            "resourceType": "Observation", "id": "lahore-observation-001",
            "subject": {"reference": "Patient/demo-patient-0001"},
            "status": "final", "code": {"text": "Synthetic observation"},
            "valueString": "Synthetic demo value"
        }}
    )
    assert lahore.status_code == 201

    patient_headers = {"Authorization": "Bearer patient-secret"}
    timeline = client.get(
        "/api/v1/patients/demo-patient-0001/records", headers=patient_headers
    )
    assert timeline.status_code == 200
    assert timeline.json()["record_count"] == 2
    assert timeline.json()["source_providers"] == [
        "hospital-demo-001", "hospital-demo-002"
    ]
    assert {r["resource_id"] for r in timeline.json()["records"]} == {
        "karachi-visit-001", "lahore-observation-001"
    }
    assert all(r["recorded_at"] for r in timeline.json()["records"])

    # The citizen grants the Lahore treating organization access to both types.
    consent = client.post(
        "/api/v1/patients/demo-patient-0001/consents",
        headers=patient_headers,
        json={
            "organization_id": "hospital-demo-002",
            "resource_types": ["Encounter", "Observation"],
            "expires_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
        }
    )
    assert consent.status_code == 201

    # Lahore's clinician can now see the permitted history from BOTH providers.
    cross_hospital = client.get(
        "/api/v1/clinicians/patients/demo-patient-0001/records",
        headers={"Authorization": "Bearer lahore-doctor-secret"}
    )
    assert cross_hospital.status_code == 200
    assert cross_hospital.json()["record_count"] == 2
    assert cross_hospital.json()["source_providers"] == [
        "hospital-demo-001", "hospital-demo-002"
    ]

    # Revocation immediately closes cross-hospital access.
    revoked = client.post(
        f"/api/v1/patients/demo-patient-0001/consents/{consent.json()['consent_id']}/revoke",
        headers=patient_headers
    )
    assert revoked.status_code == 200
    assert client.get(
        "/api/v1/clinicians/patients/demo-patient-0001/records",
        headers={"Authorization": "Bearer lahore-doctor-secret"}
    ).status_code == 403



def test_npi_link_enables_patient_and_clinician_access_without_moving_records(client, monkeypatch):
    add_record(client, "npi-linked-condition")
    npi="npi-demo-0123456789abcdef0123456789abcdef"
    monkeypatch.setenv("HEALTH_IDENTITY_LINK_TOKEN","link-secret")
    link=client.post("/api/v1/identity-links",headers={"X-Identity-Link-Key":"link-secret"},
        json={"npi":npi,"patient_key":"demo-patient-0001"})
    assert link.status_code==201
    assert client.post("/api/v1/identity-links",headers={"X-Identity-Link-Key":"link-secret"},
        json={"npi":npi,"patient_key":"demo-patient-0001"}).status_code==201
    assert client.post("/api/v1/identity-links",headers={"X-Identity-Link-Key":"wrong"},
        json={"npi":"npi-demo-abcdef0123456789abcdef0123456789","patient_key":"demo-patient-0002"}).status_code==401
    monkeypatch.setenv("HEALTH_PATIENT_TOKENS",json.dumps({"npi-patient-secret":npi}))
    patient_headers={"Authorization":"Bearer npi-patient-secret"}
    timeline=client.get(f"/api/v1/patients/{npi}/records",headers=patient_headers)
    assert timeline.status_code==200 and timeline.json()["record_count"]==1
    consent=client.post(f"/api/v1/patients/{npi}/consents",headers=patient_headers,json={
        "organization_id":"hospital-demo-002","resource_types":["Condition"],
        "expires_at":(datetime.now(timezone.utc)+timedelta(days=1)).isoformat()})
    assert consent.status_code==201
    dashboard=client.get(f"/api/v1/patients/{npi}/consents",headers=patient_headers)
    assert dashboard.status_code==200 and dashboard.json()["consents"][0]["status"]=="ACTIVE"
    clinical=client.get(f"/api/v1/clinicians/patients/{npi}/records",
        headers={"Authorization":"Bearer lahore-doctor-secret"})
    assert clinical.status_code==200 and clinical.json()["record_count"]==1
