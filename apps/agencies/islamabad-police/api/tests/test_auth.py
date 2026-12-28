from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException

from app import auth


@pytest.fixture()
def oidc_keys(monkeypatch):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = private_key.public_key()
    monkeypatch.setattr(auth, "ISSUER", "https://identity.example.test/")
    monkeypatch.setattr(auth, "AUDIENCE", "islamabad-police-api")
    monkeypatch.setattr(
        auth, "_jwks",
        SimpleNamespace(get_signing_key_from_jwt=lambda token: SimpleNamespace(key=public_key)),
    )
    return private_key


def signed_token(private_key, **overrides):
    now = datetime.now(timezone.utc)
    claims = {
        "iss": "https://identity.example.test/",
        "aud": "islamabad-police-api",
        "sub": "citizen-123",
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "agency": "ISLAMABAD_POLICE",
        "roles": ["CITIZEN"],
        "org_units": [],
    }
    claims.update(overrides)
    return jwt.encode(claims, private_key, algorithm="RS256")


def test_valid_rs256_token_returns_verified_principal(oidc_keys):
    token = signed_token(oidc_keys)

    principal = auth.current_principal(f"Bearer {token}")

    assert principal == {
        "subject": "citizen-123",
        "roles": ["CITIZEN"],
        "org_units": [],
        "agency": "ISLAMABAD_POLICE",
        "agency_intake": False,
    }


@pytest.mark.parametrize(
    "claims",
    [
        {"iss": "https://untrusted.example.test/"},
        {"aud": "another-api"},
        {"agency": "OTHER_AGENCY"},
        {"sub": ""},
        {"roles": "CITIZEN"},
        {"org_units": "G-10"},
        {"agency_intake": "true"},
    ],
)
def test_invalid_issuer_audience_and_scope_claims_are_rejected(oidc_keys, claims):
    token = signed_token(oidc_keys, **claims)

    with pytest.raises(HTTPException) as error:
        auth.current_principal(f"Bearer {token}")

    assert error.value.status_code == 401


def test_expired_token_is_rejected(oidc_keys):
    expired = datetime.now(timezone.utc) - timedelta(minutes=10)
    token = signed_token(oidc_keys, iat=expired - timedelta(minutes=5), exp=expired)

    with pytest.raises(HTTPException) as error:
        auth.current_principal(f"Bearer {token}")

    assert error.value.status_code == 401


def test_tampered_signature_is_rejected(oidc_keys):
    token = signed_token(oidc_keys)
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    tampered = jwt.encode(
        jwt.decode(token, options={"verify_signature": False}),
        other_key,
        algorithm="RS256",
    )

    with pytest.raises(HTTPException) as error:
        auth.current_principal(f"Bearer {tampered}")

    assert error.value.status_code == 401


def test_missing_bearer_or_unconfigured_oidc_fails_closed(monkeypatch):
    monkeypatch.setattr(auth, "ISSUER", "")
    monkeypatch.setattr(auth, "_jwks", None)

    with pytest.raises(HTTPException) as error:
        auth.current_principal(None)

    assert error.value.status_code == 503
