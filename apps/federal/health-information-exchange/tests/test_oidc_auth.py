import time
from types import SimpleNamespace
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from app import health_exchange_main as api

real_oidc_session_is_active = api.oidc_session_is_active

class StubJwks:
    def __init__(self,key): self.key=key
    def get_signing_key_from_jwt(self,token): return SimpleNamespace(key=self.key)

@pytest.fixture
def oidc(monkeypatch):
    private=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    monkeypatch.setattr(api,"OIDC_REQUIRED",True)
    monkeypatch.setattr(api,"OIDC_ISSUER","https://identity.example.test")
    monkeypatch.setattr(api,"OIDC_AUDIENCE","pakistan-xroad-apis")
    monkeypatch.setattr(api,"OIDC_JWKS",StubJwks(private.public_key()))
    monkeypatch.setattr(api,"oidc_session_is_active",lambda raw:True)
    monkeypatch.setattr(api,"canonical_patient_key",lambda npi:"demo-patient-001")
    def issue(**overrides):
        claims={"iss":"https://identity.example.test","aud":"pakistan-xroad-apis","sub":"subject-123","iat":int(time.time()),"exp":int(time.time())+300,"roles":["PATIENT"],"npi":"npi-demo-123"}
        claims.update(overrides)
        return jwt.encode(claims,private,algorithm="RS256")
    return issue

def test_patient_clinician_and_pharmacy_roles_from_oidc(oidc):
    assert api.patient("Bearer "+oidc())=="demo-patient-001"
    clinician=api.clinician("Bearer "+oidc(roles=["CLINICIAN"],actor_id="doctor-4",organization_id="hospital-2"))
    assert clinician=={"actor_id":"doctor-4","organization_id":"hospital-2","roles":["CLINICIAN"]}
    assert api.pharmacy("Bearer "+oidc(roles=["PHARMACY"],pharmacy_id="pharmacy-3"))=="pharmacy-3"

def test_oidc_rejects_invalid_audience_and_role(oidc):
    with pytest.raises(HTTPException):
        api.clinician("Bearer "+oidc(aud="another-api",roles=["CLINICIAN"],organization_id="hospital-2"))
    with pytest.raises(HTTPException):
        api.patient("Bearer "+oidc(roles=["CLINICIAN"]))

def test_provider_machine_identity_requires_service_scope(oidc):
    assert api.provider(authorization="Bearer "+oidc(roles=["PROVIDER"],provider_id="provider-9",scope="xroad.service"))=="provider-9"
    with pytest.raises(HTTPException):
        api.provider(authorization="Bearer "+oidc(roles=["PROVIDER"],provider_id="provider-9",scope="openid"))

def test_health_exchange_rejects_malformed_role_claims(oidc):
    for role_claim in ([["PATIENT"]], "PATIENT"):
        with pytest.raises(HTTPException) as error:
            api.patient("Bearer " + oidc(roles=role_claim))
        assert error.value.status_code == 403
    with pytest.raises(HTTPException) as clinician_error:
        api.clinician("Bearer " + oidc(roles=[["CLINICIAN"]], organization_id="hospital-2"))
    assert clinician_error.value.status_code == 401
    with pytest.raises(HTTPException) as pharmacy_error:
        api.pharmacy("Bearer " + oidc(roles=[["PHARMACY"]]))
    assert pharmacy_error.value.status_code == 403
    with pytest.raises(HTTPException) as provider_error:
        api.provider(authorization="Bearer " + oidc(roles=[["PROVIDER"]], scope="xroad.service"))
    assert provider_error.value.status_code == 403

def test_health_exchange_rejects_revoked_oidc_session(oidc, monkeypatch):
    monkeypatch.setattr(api, "oidc_session_is_active", lambda raw: False)
    with pytest.raises(HTTPException):
        api.patient("Bearer " + oidc())

@pytest.mark.parametrize("payload,content_type,expected",[(b'{"active":true}',"application/json",True),(b'{"active":true}',"text/plain",False),(b"x"*65537,"application/json",False),(b"[]","application/json",False)])
def test_introspection_rejects_oversized_or_invalid_responses(oidc,monkeypatch,payload,content_type,expected):
    class Response:
        headers={"Content-Type":content_type}
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def read(self,size): assert size==65537; return payload
    monkeypatch.setattr(api,"OIDC_INTROSPECTION_REQUIRED",True)
    monkeypatch.setattr(api,"OIDC_INTROSPECTION_CLIENT_ID","client")
    monkeypatch.setattr(api,"OIDC_INTROSPECTION_CLIENT_SECRET","secret")
    monkeypatch.setattr(api.urllib.request,"urlopen",lambda request,timeout:Response())
    assert real_oidc_session_is_active("opaque-token") is expected
