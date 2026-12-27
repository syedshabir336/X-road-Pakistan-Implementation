import time
from types import SimpleNamespace
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from app import main as api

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
    def issue(**overrides):
        claims={"iss":"https://identity.example.test","aud":"pakistan-xroad-apis","sub":"education-user-1","iat":int(time.time()),"exp":int(time.time())+300,"roles":["SCHOOL_REGISTRAR"],"education_role":"SCHOOL_REGISTRAR","actor_id":"registrar-1","institution_id":"SYN-SCHOOL-01"}
        claims.update(overrides)
        return jwt.encode(claims,private,algorithm="RS256")
    return issue

def test_education_actor_uses_verified_role_and_institution_claims(oidc):
    actor=api.actor_from_header(authorization="Bearer "+oidc())
    assert actor.actor_id=="registrar-1"
    assert actor.role=="SCHOOL_REGISTRAR"
    assert actor.institution_id=="SYN-SCHOOL-01"

def test_education_actor_rejects_role_not_present_in_signed_roles(oidc):
    with pytest.raises(HTTPException):
        api.actor_from_header(authorization="Bearer "+oidc(education_role="HEC_OFFICER"))
    with pytest.raises(HTTPException):
        api.actor_from_header(authorization="Bearer "+oidc(aud="wrong-api"))


def test_education_registry_rejects_revoked_oidc_session(oidc, monkeypatch):
    monkeypatch.setattr(api, "oidc_session_is_active", lambda raw: False)
    with pytest.raises(HTTPException):
        api.actor_from_header(authorization="Bearer " + oidc())
