import time
from types import SimpleNamespace
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException
from app import centre_security, citizen_security
from app.models import CitizenAccount, Citizen

class StubJwks:
    def __init__(self,key): self.key=key
    def get_signing_key_from_jwt(self,token): return SimpleNamespace(key=self.key)

class FakeDB:
    def get(self,model,key):
        if model is CitizenAccount: return object()
        if model is Citizen: return SimpleNamespace(identity_status="ACTIVE")
        return None

@pytest.fixture
def signed(monkeypatch):
    private=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    for module in (centre_security,citizen_security):
        monkeypatch.setattr(module,"OIDC_REQUIRED",True)
        monkeypatch.setattr(module,"OIDC_ISSUER","https://identity.example.test")
        monkeypatch.setattr(module,"OIDC_AUDIENCE","pakistan-xroad-apis")
        monkeypatch.setattr(module,"OIDC_JWKS",StubJwks(private.public_key()))
    def issue(**overrides):
        claims={"iss":"https://identity.example.test","aud":"pakistan-xroad-apis","sub":"user-1","iat":int(time.time()),"exp":int(time.time())+300,"roles":["CITIZEN"],"citizen_id":"SYN-CIT-001"}
        claims.update(overrides)
        return jwt.encode(claims,private,algorithm="RS256")
    return issue

def test_nadra_centre_staff_uses_oidc_claims(signed):
    token=signed(roles=["CENTRE_SUPERVISOR"],staff_id="staff-1",centre_id="centre-1")
    result=centre_security.require_centre_staff("Bearer "+token)
    assert result=={"staff_id":"staff-1","centre_id":"centre-1","roles":["CENTRE_SUPERVISOR"]}

def test_nadra_citizen_requires_active_linked_account(signed):
    token=signed()
    assert citizen_security.require_citizen("Bearer "+token,FakeDB())=="SYN-CIT-001"
    with pytest.raises(HTTPException):
        citizen_security.require_citizen("Bearer "+signed(roles=["PATIENT"]),FakeDB())

def test_nadra_centre_staff_rejects_unhashable_role_claim(signed):
    token=signed(roles=[["CENTRE_SUPERVISOR"]],staff_id="staff-1",centre_id="centre-1")
    with pytest.raises(HTTPException) as error:
        centre_security.require_centre_staff("Bearer "+token)
    assert error.value.status_code==403

def test_nadra_centre_staff_rejects_revoked_session(signed, monkeypatch):
    monkeypatch.setattr(centre_security,"oidc_session_is_active",lambda raw:False)
    token=signed(roles=["CENTRE_SUPERVISOR"],staff_id="staff-1",centre_id="centre-1")
    with pytest.raises(HTTPException):
        centre_security.require_centre_staff("Bearer "+token)


def test_nadra_citizen_rejects_revoked_session(signed, monkeypatch):
    monkeypatch.setattr(citizen_security,"oidc_session_is_active",lambda raw:False)
    with pytest.raises(HTTPException):
        citizen_security.require_citizen("Bearer "+signed(),FakeDB())
