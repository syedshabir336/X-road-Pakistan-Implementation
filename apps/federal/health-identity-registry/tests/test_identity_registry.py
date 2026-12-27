import json
from datetime import date, timedelta
import pytest
from fastapi.testclient import TestClient
from app import identity_registry_main as api

@pytest.fixture()
def client(tmp_path,monkeypatch):
    monkeypatch.setattr(api,"DB",str(tmp_path/"nhi.db"))
    monkeypatch.setattr(api,"PEPPER","test-only-pepper-value-with-at-least-32-bytes")
    monkeypatch.setenv("NHI_REGISTRAR_TOKENS",json.dumps({"registrar-secret":{"actor_id":"registrar-demo","roles":["REGISTRAR"]}}))
    monkeypatch.setenv("NHI_PATIENT_TOKENS",json.dumps({"patient-secret":"npi-demo-patient1"}))
    def mock_xroad(env,payload):
        if "PASSPORT" in env: return {"identity_status":"VERIFIED"}
        if "VISA" in env:
            expired=payload.get("visa_reference")=="DEMO-VISA-002"
            return {"visa_status":"EXPIRED" if expired else "VALID","visa_category":"VISIT" if expired else "BUSINESS","visa_expiry":"2020-01-01" if expired else future()}
        return {"registration_status":"VERIFIED"}
    monkeypatch.setattr(api,"xroad_post",mock_xroad)
    with TestClient(api.app) as c: yield c


def test_startup_rejects_missing_or_weak_fingerprint_secret(monkeypatch):
    monkeypatch.setattr(api,"PEPPER","short-demo-secret")
    with pytest.raises(RuntimeError,match="NHI_FINGERPRINT_SECRET"):
        api.init()

H={"Authorization":"Bearer registrar-secret"}
def future(): return (date.today()+timedelta(days=365)).isoformat()

def test_citizen_registration_and_mock_verification(client):
    r=client.post("/api/v1/identities/citizens",headers=H,json={"full_name":"Demo Citizen","date_of_birth":"1990-01-01","document_type":"CNIC","document_number":"DEMO-VERIFIED","issuing_country":"PK"})
    assert r.status_code==201
    npi=r.json()["npi"]
    assert client.post(f"/api/v1/identities/{npi}/verify",headers=H).json()["identity_status"]=="VERIFIED"

def test_foreigner_has_separate_identity_and_visa_status(client):
    r=client.post("/api/v1/identities/foreigners",headers=H,json={"full_name":"Demo Visitor","date_of_birth":"1985-02-03","passport_number":"DEMO-VERIFIED","passport_country":"US","passport_expiry":future(),"visa_reference":"DEMO-VISA-001","visa_category":"BUSINESS","visa_expiry":future()})
    assert r.status_code==201
    npi=r.json()["npi"]
    result=client.post(f"/api/v1/identities/{npi}/verify",headers=H).json()
    assert result["identity_status"]=="VERIFIED"
    assert result["visa"]["visa_status"]=="VALID"
    assert result["verification_mode"]=="INTERNAL_XROAD_SYNTHETIC_AUTHORITIES"

def test_expired_foreigner_visa_does_not_change_identity_status(client):
    past=(date.today()-timedelta(days=1)).isoformat()
    r=client.post("/api/v1/identities/foreigners",headers=H,json={"full_name":"Expired Demo","passport_number":"DEMO-VERIFIED","passport_country":"US","passport_expiry":future(),"visa_reference":"DEMO-VISA-002","visa_category":"VISIT","visa_expiry":past})
    npi=r.json()["npi"]
    result=client.post(f"/api/v1/identities/{npi}/verify",headers=H).json()
    assert result["identity_status"]=="VERIFIED"
    assert result["visa"]["visa_status"]=="EXPIRED"

def test_temporary_emergency_identity_can_be_created_without_documents(client):
    r=client.post("/api/v1/identities/temporary",headers=H,json={"full_name":"Unknown Emergency Patient","reason":"Unconscious on arrival"})
    assert r.status_code==201
    assert r.json()["identity_status"]=="TEMPORARY"
    assert r.json()["care_access_unaffected"] is True

def test_duplicate_document_rejected_and_raw_document_not_returned(client):
    payload={"full_name":"Citizen One","date_of_birth":"1990-01-01","document_type":"CNIC","document_number":"DEMO-UNIQUE-001","issuing_country":"PK"}
    first=client.post("/api/v1/identities/citizens",headers=H,json=payload)
    assert first.status_code==201
    assert client.post("/api/v1/identities/citizens",headers=H,json={**payload,"full_name":"Citizen Two"}).status_code==409
    assert "DEMO-UNIQUE-001" not in first.text

def test_non_synthetic_documents_and_unauthorized_registration_rejected(client):
    payload={"full_name":"Not Real","date_of_birth":"1990-01-01","document_type":"CNIC","document_number":"12345-1234567-1","issuing_country":"PK"}
    assert client.post("/api/v1/identities/citizens",headers=H,json=payload).status_code==422
    assert client.post("/api/v1/identities/citizens",json=payload).status_code==401

def test_crosswalk_is_unique_and_audited(client,monkeypatch):
    monkeypatch.setenv("NHI_HEALTH_EXCHANGE_LINK_URL","http://health-exchange-api:8000/api/v1/identity-links")
    monkeypatch.setenv("NHI_HEALTH_EXCHANGE_LINK_TOKEN","link-secret")
    class Response:
        def raise_for_status(self): pass
        def json(self): return {"status":"LINKED"}
    calls=[]
    def fake_post(url,**kwargs):
        calls.append((url,kwargs))
        return Response()
    monkeypatch.setattr(api.httpx,"post",fake_post)
    npi=client.post("/api/v1/identities/temporary",headers=H,json={"full_name":"Demo","reason":"Emergency registration"}).json()["npi"]
    payload={"system":"HEALTH_EXCHANGE","external_subject":"demo-patient-1234"}
    assert client.post(f"/api/v1/identities/{npi}/crosswalks",headers=H,json=payload).status_code==201
    assert calls and calls[0][1]["json"]=={"npi":npi,"patient_key":"demo-patient-1234"}
    assert client.post(f"/api/v1/identities/{npi}/crosswalks",headers=H,json=payload).status_code==409
    assert client.get(f"/api/v1/identities/{npi}/audit",headers=H).json()["events"]

def test_provincial_foreigner_registration_is_separate_and_audited(client):
    r=client.post("/api/v1/identities/foreigners",headers=H,json={"full_name":"Provincial Demo","passport_number":"DEMO-VERIFIED","passport_country":"CN","passport_expiry":future(),"visa_reference":"DEMO-VISA-003","visa_category":"WORK","visa_expiry":future()})
    npi=r.json()["npi"]
    added=client.post(f"/api/v1/identities/{npi}/provincial-registrations",headers=H,json={"province_code":"SD","registration_reference":"DEMO-REGISTERED"})
    assert added.status_code==201
    assert added.json()["registration_status"]=="VERIFIED"
    profile=client.get("/api/v1/me",headers={"Authorization":"Bearer patient-secret"})
    assert profile.status_code==404
    audit=client.get(f"/api/v1/identities/{npi}/audit",headers=H).json()
    assert any("PROVINCIAL_REGISTRATION_VERIFIED"==event["action"] for event in audit["events"])

def test_registrar_auth_uses_authorization_bearer_header(client):
    payload={"full_name":"Header Demo","date_of_birth":"1990-01-01","document_type":"CNIC","document_number":"DEMO-HEADER-001","issuing_country":"PK"}
    assert client.post("/api/v1/identities/citizens",json=payload).status_code==401
    response=client.post("/api/v1/identities/citizens",headers=H,json=payload)
    assert response.status_code==201


def test_patient_profile_lists_linked_health_systems_without_exposing_document_numbers(client,monkeypatch):
    npi=client.post("/api/v1/identities/temporary",headers=H,json={
        "full_name":"Profile Demo","reason":"Synthetic profile test"}).json()["npi"]
    with api.connect() as d:
        d.execute("INSERT INTO crosswalks VALUES(?,?,?,?)",
            (npi,"HEALTH_EXCHANGE","demo-patient-profile",api.iso()))
    monkeypatch.setenv("NHI_PATIENT_TOKENS",json.dumps({"profile-secret":npi}))
    profile=client.get("/api/v1/me",headers={"Authorization":"Bearer profile-secret"})
    assert profile.status_code==200
    assert profile.json()["identity"]["npi"]==npi
    assert profile.json()["linked_health_systems"]==[{
        "system":"HEALTH_EXCHANGE","external_subject":"demo-patient-profile",
        "created_at":profile.json()["linked_health_systems"][0]["created_at"]}]
    assert "document_number" not in profile.text
