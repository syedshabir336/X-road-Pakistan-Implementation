import hashlib
import hmac
import secrets
import base64
import json
import os
import urllib.parse
import urllib.request
import jwt
from datetime import datetime, timezone

from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import get_db
from .models import CitizenAccount, Citizen

OIDC_REQUIRED = os.getenv("OIDC_REQUIRED", "false").lower() == "true"
OIDC_ISSUER = os.getenv("OIDC_ISSUER", "http://localhost:8088/oidc")
OIDC_AUDIENCE = os.getenv("OIDC_API_AUDIENCE", "pakistan-xroad-apis")
OIDC_JWKS_URL = os.getenv("OIDC_JWKS_URL", "http://oidc-provider:8000/.well-known/jwks.json")
OIDC_JWKS = jwt.PyJWKClient(OIDC_JWKS_URL, cache_keys=True, lifespan=300)
OIDC_INTROSPECTION_REQUIRED = os.getenv("OIDC_INTROSPECTION_REQUIRED", "false").lower() == "true"
OIDC_INTROSPECTION_URL = os.getenv("OIDC_INTROSPECTION_URL", "http://oidc-provider:8000/introspect")
OIDC_INTROSPECTION_CLIENT_ID = os.getenv("OIDC_INTROSPECTION_CLIENT_ID", "")
OIDC_INTROSPECTION_CLIENT_SECRET = os.getenv("OIDC_INTROSPECTION_CLIENT_SECRET", "")


def oidc_session_is_active(raw: str) -> bool:
    if not OIDC_INTROSPECTION_REQUIRED:
        return True
    if not OIDC_INTROSPECTION_CLIENT_ID or not OIDC_INTROSPECTION_CLIENT_SECRET:
        return False
    try:
        credentials = base64.b64encode((OIDC_INTROSPECTION_CLIENT_ID + ":" + OIDC_INTROSPECTION_CLIENT_SECRET).encode()).decode()
        body = urllib.parse.urlencode({"token": raw}).encode()
        request = urllib.request.Request(OIDC_INTROSPECTION_URL, data=body, headers={"Authorization": "Basic " + credentials, "Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"})
        with urllib.request.urlopen(request, timeout=2) as response:
            content_type = response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
            if content_type != "application/json":
                return False
            payload = response.read(65537)
            if len(payload) > 65536:
                return False
            result = json.loads(payload.decode("utf-8"))
        if not isinstance(result, dict):
            return False
        return result.get("active") is True
    except Exception:
        return False




def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    rounds = 310_000
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, rounds)
    return "pbkdf2_sha256$" + str(rounds) + "$" + salt.hex() + "$" + digest.hex()


def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, rounds_text, salt_hex, expected = encoded.split("$", 3)
        rounds = int(rounds_text)
        if scheme != "pbkdf2_sha256" or rounds != 310_000:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), rounds).hex()
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def require_citizen(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> str:
    scheme, _, supplied = (authorization or "").partition(" ")
    if OIDC_REQUIRED:
        if scheme.lower() != "bearer" or not supplied:
            raise HTTPException(status_code=401, detail="Citizen authentication required")
        try:
            key = OIDC_JWKS.get_signing_key_from_jwt(supplied).key
            claims = jwt.decode(supplied, key, algorithms=["RS256"], issuer=OIDC_ISSUER, audience=OIDC_AUDIENCE, options={"require": ["exp", "iat", "sub", "iss", "aud"]})
            if not oidc_session_is_active(supplied): raise ValueError("Inactive OIDC session")
        except Exception as exc:
            raise HTTPException(status_code=401, detail="OIDC access token validation failed") from exc
        citizen_id = claims.get("citizen_id")
        if "CITIZEN" not in claims.get("roles", []) or not isinstance(citizen_id, str) or not citizen_id:
            raise HTTPException(status_code=403, detail="Citizen role and citizen_id claim required")
        citizen = db.get(Citizen, citizen_id)
        if citizen is None or citizen.identity_status != "ACTIVE":
            raise HTTPException(status_code=403, detail="Citizen account is inactive or not activated")
        return citizen_id
    if scheme.lower() != "bearer" or not supplied:
        raise HTTPException(status_code=401, detail="Citizen authentication required")
    account = db.scalar(select(CitizenAccount).where(CitizenAccount.session_token_hash == token_hash(supplied)))
    if not account or not account.session_expires_at:
        raise HTTPException(status_code=401, detail="Invalid or expired citizen session")
    expires = account.session_expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if expires <= datetime.now(timezone.utc):
        raise HTTPException(status_code=401, detail="Invalid or expired citizen session")
    return account.citizen_id
