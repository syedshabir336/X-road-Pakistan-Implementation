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

def test_identity_verification_requires_signed_authorized_role(monkeypatch):
    private=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    monkeypatch.setattr(api,"OIDC_REQUIRED",True)
    monkeypatch.setattr(api,"OIDC_ISSUER","https://identity.example.test")
    monkeypatch.setattr(api,"OIDC_AUDIENCE","pakistan-xroad-apis")
    monkeypatch.setattr(api,"OIDC_JWKS",StubJwks(private.public_key()))
    claims={"iss":"https://identity.example.test","aud":"pakistan-xroad-apis","sub":"officer-1","iat":int(time.time()),"exp":int(time.time())+300,"roles":["IDENTITY_VERIFIER"]}
    token=jwt.encode(claims,private,algorithm="RS256")
    assert api.require_identity_verifier("Bearer "+token)["sub"]=="officer-1"
    bad=jwt.encode({**claims,"roles":["PATIENT"]},private,algorithm="RS256")
    with pytest.raises(HTTPException):
        api.require_identity_verifier("Bearer "+bad)

def test_identity_verification_rejects_revoked_provider_session(monkeypatch):
    private=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    monkeypatch.setattr(api,"OIDC_REQUIRED",True)
    monkeypatch.setattr(api,"OIDC_ISSUER","https://identity.example.test")
    monkeypatch.setattr(api,"OIDC_AUDIENCE","pakistan-xroad-apis")
    monkeypatch.setattr(api,"OIDC_JWKS",StubJwks(private.public_key()))
    monkeypatch.setattr(api,"oidc_session_is_active",lambda raw:False)
    claims={"iss":"https://identity.example.test","aud":"pakistan-xroad-apis","sub":"officer-1","iat":int(time.time()),"exp":int(time.time())+300,"roles":["IDENTITY_VERIFIER"]}
    token=jwt.encode(claims,private,algorithm="RS256")
    with pytest.raises(HTTPException):
        api.require_identity_verifier("Bearer "+token)
