import pytest
from fastapi.testclient import TestClient
from app import foreign_registry_main as api
@pytest.fixture()
def client(tmp_path,monkeypatch):
 monkeypatch.setattr(api,"DB",str(tmp_path/"foreign.db")); monkeypatch.setattr(api,"SECRET","test-secret")
 monkeypatch.setenv("FOREIGN_REGISTRY_INGRESS_TOKEN","ingress-test-token")
 with TestClient(api.app) as c: yield c
H={"X-Road-Client":"TEST/GOV/PK-DEMO-FEDERAL/HEALTH-IDENTITY","X-Request-ID":"test-correlation","X-Trusted-Ingress-Token":"ingress-test-token"}
def test_passport_visa_and_border_history_are_synthetic_and_linked(client):
 p={"passport_number":"DEMO-VERIFIED","issuing_country":"US"}
 assert client.post("/api/v1/passports/verify",headers=H,json=p).json()["verified"] is True
 v=client.post("/api/v1/visas/verify",headers=H,json={**p,"visa_reference":"DEMO-VISA-001"}).json()
 assert v["visa_status"]=="VALID"
 assert client.get("/api/v1/border-movements",headers=H,params=p).json()["movements"][0]["port_code"]=="KHI"
def test_provincial_assertion_is_separate(client):
 p={"registration_reference":"DEMO-REGISTERED","province_code":"SD"}
 assert client.post("/api/v1/provincial-registrations/verify",headers=H,json=p).json()["registration_status"]=="ACTIVE"
def test_provider_rejects_calls_without_xroad_member_context(client):
 p={"passport_number":"DEMO-VERIFIED","issuing_country":"US"}
 assert client.post("/api/v1/passports/verify",json=p).status_code==403
 assert client.post("/api/v1/passports/verify",headers={"X-Road-Client":"UNTRUSTED","X-Trusted-Ingress-Token":"ingress-test-token"},json=p).status_code==403
def test_unknown_synthetic_passport_is_not_verified(client):
 p={"passport_number":"DEMO-NOT-FOUND","issuing_country":"US"}
 assert client.post("/api/v1/passports/verify",headers=H,json=p).json()["verified"] is False

def test_expired_visa_is_reported_by_provider(client):
 p={"passport_number":"DEMO-VERIFIED","issuing_country":"US","visa_reference":"DEMO-VISA-002"}
 result=client.post("/api/v1/visas/verify",headers=H,json=p).json()
 assert result["visa_status"]=="EXPIRED"

def test_valid_xroad_header_without_ingress_token_is_rejected(client):
 p={"passport_number":"DEMO-VERIFIED","issuing_country":"US"}
 assert client.post("/api/v1/passports/verify",headers={"X-Road-Client":"TEST/GOV/PK-DEMO-FEDERAL/HEALTH-IDENTITY"},json=p).status_code==403
