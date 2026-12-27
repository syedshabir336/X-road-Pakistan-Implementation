import time
from types import SimpleNamespace
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from app import balochistan_civil_auth as auth

class StubJwks:
    def __init__(self,key): self.key=key
    def get_signing_key_from_jwt(self,token): return SimpleNamespace(key=self.key)

def test_civil_registry_validates_oidc_issuer_audience_and_local_user_mapping(monkeypatch):
    private=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    monkeypatch.setattr(auth,"OIDC_REQUIRED",True)
    monkeypatch.setattr(auth,"OIDC_ISSUER","https://identity.example.test")
    monkeypatch.setattr(auth,"OIDC_AUDIENCE","pakistan-xroad-apis")
    monkeypatch.setattr(auth,"OIDC_JWKS",StubJwks(private.public_key()))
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
