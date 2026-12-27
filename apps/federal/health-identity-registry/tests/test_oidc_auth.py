import time
from types import SimpleNamespace
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from app import identity_registry_main as api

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
    def issue(**overrides):
        claims={"iss":"https://identity.example.test","aud":"pakistan-xroad-apis","sub":"subject-123","iat":int(time.time()),"exp":int(time.time())+300,"roles":["PATIENT"],"npi":"npi-demo-123"}
        claims.update(overrides)
        return jwt.encode(claims,private,algorithm="RS256")
    return issue

def test_patient_and_registrar_roles_from_verified_oidc_claims(oidc):
    patient_token=oidc()
    assert api.patient("Bearer "+patient_token)=="npi-demo-123"
    registrar_token=oidc(roles=["REGISTRAR"],actor_id="registrar-7")
    assert api.registrar("Bearer "+registrar_token)=="registrar-7"

def test_oidc_rejects_wrong_issuer_and_missing_patient_role(oidc):
    with pytest.raises(HTTPException):
        api.patient("Bearer "+oidc(iss="https://attacker.invalid"))
    with pytest.raises(HTTPException):
        api.patient("Bearer "+oidc(roles=["CLINICIAN"]))

def test_health_identity_rejects_malformed_role_claims(oidc):
    with pytest.raises(HTTPException) as patient_error:
        api.patient("Bearer " + oidc(roles=[["PATIENT"]]))
    assert patient_error.value.status_code == 403
    with pytest.raises(HTTPException) as registrar_error:
        api.registrar("Bearer " + oidc(roles="REGISTRAR", npi=None))
    assert registrar_error.value.status_code == 403

def test_health_identity_rejects_revoked_oidc_session(oidc, monkeypatch):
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
