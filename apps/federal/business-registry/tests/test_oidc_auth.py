import time
from types import SimpleNamespace
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from app import business_registry_main as api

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
        claims={"iss":"https://identity.example.test","aud":"pakistan-xroad-apis","sub":"registrar-1","iat":int(time.time()),"exp":int(time.time())+300,"roles":["REGISTRAR"],"authority":"PROVINCIAL_REGISTRAR","province":"SINDH","registrar_id":"registrar-sindh-1"}
        claims.update(overrides)
        return jwt.encode(claims,private,algorithm="RS256")
    return issue

def test_oidc_registrar_jurisdiction_and_provisioning_role(oidc):
    actor=api.require_registrar_key(authorization="Bearer "+oidc())
    assert actor["registrar_id"]=="registrar-sindh-1"
    assert actor["authority"]=="PROVINCIAL_REGISTRAR"
    assert actor["province"]=="SINDH"
    assert api.require_provisioning_key(authorization="Bearer "+oidc(roles=["CREDENTIAL_ADMIN"],operator_id="operator-1"))=="operator-1"

def test_oidc_business_registry_rejects_wrong_jurisdiction_and_role(oidc):
    with pytest.raises(HTTPException):
        api.require_registrar_key(authorization="Bearer "+oidc(authority="UNKNOWN"))
    with pytest.raises(HTTPException):
        api.require_provisioning_key(authorization="Bearer "+oidc(roles=["REGISTRAR"]))


def test_oidc_rejects_revoked_provider_session(oidc, monkeypatch):
    monkeypatch.setattr(api, "oidc_session_is_active", lambda raw: False)
    with pytest.raises(HTTPException) as error:
        api.verified_oidc("Bearer " + oidc())
    assert error.value.status_code == 401


def test_oidc_rejects_malformed_role_claims_without_server_error(oidc):
    malformed = oidc(roles=[["REGISTRAR"]])
    with pytest.raises(HTTPException) as registrar_error:
        api.require_registrar_key(authorization="Bearer " + malformed)
    assert registrar_error.value.status_code == 403

    malformed_admin = oidc(roles=[["CREDENTIAL_ADMIN"]])
    with pytest.raises(HTTPException) as provisioning_error:
        api.require_provisioning_key(authorization="Bearer " + malformed_admin)
    assert provisioning_error.value.status_code == 403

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
