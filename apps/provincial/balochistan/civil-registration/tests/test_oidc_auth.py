import time
from types import SimpleNamespace
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from app import balochistan_civil_auth as auth

real_oidc_session_is_active = auth.oidc_session_is_active

class StubJwks:
    def __init__(self,key): self.key=key
    def get_signing_key_from_jwt(self,token): return SimpleNamespace(key=self.key)

def test_civil_registry_validates_oidc_issuer_audience_and_local_user_mapping(monkeypatch):
    private=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    monkeypatch.setattr(auth,"OIDC_REQUIRED",True)
    monkeypatch.setattr(auth,"OIDC_ISSUER","https://identity.example.test")
    monkeypatch.setattr(auth,"OIDC_AUDIENCE","pakistan-xroad-apis")
    monkeypatch.setattr(auth,"OIDC_JWKS",StubJwks(private.public_key()))
    monkeypatch.setattr(auth,"oidc_session_is_active",lambda raw:True)
    claims={"iss":"https://identity.example.test","aud":"pakistan-xroad-apis","sub":"oidc-subject","iat":int(time.time()),"exp":int(time.time())+300,"user_id":"civil-user-9","civil_subject":"civil-subject-9","roles":["REGISTRAR"],"office_code":"LG-DEMO-QTA"}
    token=jwt.encode(claims,private,algorithm="RS256")
    result=auth.verify_access_token(token)
    assert result["user_id"]=="civil-user-9"
    assert result["subject"]=="civil-subject-9"
    assert result["office_code"]=="LG-DEMO-QTA"

def test_civil_registry_rejects_invalid_oidc_claims(monkeypatch):
    private=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    monkeypatch.setattr(auth,"OIDC_REQUIRED",True)
    monkeypatch.setattr(auth,"OIDC_ISSUER","https://identity.example.test")
    monkeypatch.setattr(auth,"OIDC_AUDIENCE","pakistan-xroad-apis")
    monkeypatch.setattr(auth,"OIDC_JWKS",StubJwks(private.public_key()))
    claims={"iss":"https://attacker.invalid","aud":"pakistan-xroad-apis","sub":"oidc-subject","iat":int(time.time()),"exp":int(time.time())+300,"user_id":"civil-user-9","roles":["REGISTRAR"]}
    assert auth.verify_access_token(jwt.encode(claims,private,algorithm="RS256")) is None

def test_civil_registry_can_resolve_oidc_by_stable_subject(monkeypatch):
    private=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    monkeypatch.setattr(auth,"OIDC_REQUIRED",True)
    monkeypatch.setattr(auth,"OIDC_ISSUER","https://identity.example.test")
    monkeypatch.setattr(auth,"OIDC_AUDIENCE","pakistan-xroad-apis")
    monkeypatch.setattr(auth,"OIDC_JWKS",StubJwks(private.public_key()))
    monkeypatch.setattr(auth,"oidc_session_is_active",lambda raw:True)
    monkeypatch.setattr(auth,"oidc_session_is_active",lambda raw:True)
    claims={"iss":"https://identity.example.test","aud":"pakistan-xroad-apis","sub":"oidc-subject","iat":int(time.time()),"exp":int(time.time())+300,"civil_subject":"civil-subject-9","roles":["REGISTRAR"]}
    result=auth.verify_access_token(jwt.encode(claims,private,algorithm="RS256"))
    assert result["user_id"] is None
    assert result["subject"]=="civil-subject-9"

def test_civil_registry_rejects_revoked_oidc_session(monkeypatch):
    private=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    monkeypatch.setattr(auth,"OIDC_REQUIRED",True)
    monkeypatch.setattr(auth,"OIDC_ISSUER","https://identity.example.test")
    monkeypatch.setattr(auth,"OIDC_AUDIENCE","pakistan-xroad-apis")
    monkeypatch.setattr(auth,"OIDC_JWKS",StubJwks(private.public_key()))
    monkeypatch.setattr(auth,"oidc_session_is_active",lambda raw:False)
    claims={"iss":"https://identity.example.test","aud":"pakistan-xroad-apis","sub":"oidc-subject","iat":int(time.time()),"exp":int(time.time())+300,"civil_subject":"civil-subject-9","roles":["REGISTRAR"]}
    assert auth.verify_access_token(jwt.encode(claims,private,algorithm="RS256")) is None

@pytest.mark.parametrize("payload,content_type,expected",[(b'{"active":true}',"application/json",True),(b'{"active":true}',"text/plain",False),(b"x"*65537,"application/json",False),(b"[]","application/json",False)])
def test_introspection_rejects_oversized_or_invalid_responses(monkeypatch,payload,content_type,expected):
    class Response:
        headers={"Content-Type":content_type}
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def read(self,size): assert size==65537; return payload
    monkeypatch.setattr(auth,"OIDC_INTROSPECTION_REQUIRED",True)
    monkeypatch.setattr(auth,"OIDC_INTROSPECTION_CLIENT_ID","client")
    monkeypatch.setattr(auth,"OIDC_INTROSPECTION_CLIENT_SECRET","secret")
    monkeypatch.setattr(auth.urllib.request,"urlopen",lambda request,timeout:Response())
    assert real_oidc_session_is_active("opaque-token") is expected
