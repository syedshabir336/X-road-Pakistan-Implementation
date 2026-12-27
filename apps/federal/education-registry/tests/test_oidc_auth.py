import time
from types import SimpleNamespace
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from app import main as api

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


@pytest.mark.parametrize("payload,content_type,expected", [
    (b'{"active":true}', "application/json", True),
    (b'{"active":true}', "text/plain", False),
    (b"x" * 65537, "application/json", False),
    (b"[]", "application/json", False),
])
def test_introspection_rejects_oversized_or_invalid_responses(oidc, monkeypatch, payload, content_type, expected):
    class Response:
        headers = {"Content-Type": content_type}
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def read(self, size):
            assert size == 65537
            return payload
    monkeypatch.setattr(api, "OIDC_INTROSPECTION_REQUIRED", True)
    monkeypatch.setattr(api, "OIDC_INTROSPECTION_CLIENT_ID", "client")
    monkeypatch.setattr(api, "OIDC_INTROSPECTION_CLIENT_SECRET", "secret")
    monkeypatch.setattr(api.urllib.request, "urlopen", lambda request, timeout: Response())
    assert real_oidc_session_is_active("opaque-token") is expected


def test_student_oidc_role_requires_reserved_student_reference(oidc):
    token=oidc(roles=["STUDENT"],education_role="STUDENT",student_ref="SYN-STU-0009")
    actor=api.actor_from_header(authorization="Bearer "+token)
    assert actor.role=="STUDENT"
    assert actor.student_ref=="SYN-STU-0009"
    with pytest.raises(HTTPException):
        api.actor_from_header(authorization="Bearer "+oidc(roles=["STUDENT"],education_role="STUDENT",student_ref="OTHER-0009"))
    with pytest.raises(HTTPException):
        api.actor_from_header(authorization="Bearer "+oidc(roles=["STUDENT"],education_role="STUDENT",student_ref=None))
