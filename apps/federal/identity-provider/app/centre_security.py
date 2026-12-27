import hmac
import json
import base64
import json
import os
import urllib.parse
import urllib.request
import jwt

from fastapi import Header, HTTPException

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




def require_centre_staff(authorization: str | None = Header(default=None)) -> dict:
    """Authenticate a demo centre operator using OIDC or the legacy local demo key map."""
    if OIDC_REQUIRED:
        scheme, _, supplied = (authorization or "").partition(" ")
        if scheme.lower() != "bearer" or not supplied:
            raise HTTPException(status_code=401, detail="Centre staff authentication required")
        try:
            key = OIDC_JWKS.get_signing_key_from_jwt(supplied).key
            claims = jwt.decode(supplied, key, algorithms=["RS256"], issuer=OIDC_ISSUER, audience=OIDC_AUDIENCE, options={"require": ["exp", "iat", "sub", "iss", "aud"]})
            if not oidc_session_is_active(supplied): raise ValueError("Inactive OIDC session")
        except Exception as exc:
            raise HTTPException(status_code=401, detail="OIDC access token validation failed") from exc
        staff_id, centre_id, roles = claims.get("staff_id"), claims.get("centre_id"), claims.get("roles")
        if not isinstance(roles, list) or not all(isinstance(role, str) for role in roles) or not set(roles).intersection({"CENTRE_SUPERVISOR", "NADRA_ADMIN"}):
            raise HTTPException(status_code=403, detail="Centre staff role required")
        if not isinstance(staff_id, str) or not staff_id or not isinstance(centre_id, str) or not centre_id:
            raise HTTPException(status_code=403, detail="Centre staff identity is incomplete")
        return {"staff_id": staff_id, "centre_id": centre_id, "roles": roles}
    raw = os.getenv("NADRA_CENTRE_API_KEYS", "").strip()
    if not raw:
        raise HTTPException(status_code=503, detail="Centre staff authentication is not configured")
    try:
        configured = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=503, detail="Centre staff authentication is misconfigured") from exc
    if not isinstance(configured, dict):
        raise HTTPException(status_code=503, detail="Centre staff authentication is misconfigured")
    scheme, _, supplied = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not supplied:
        raise HTTPException(status_code=401, detail="Centre staff authentication required")
    claims = None
    for candidate, value in configured.items():
        if isinstance(candidate, str) and hmac.compare_digest(candidate, supplied):
            claims = value
    if not isinstance(claims, dict):
        raise HTTPException(status_code=401, detail="Invalid centre staff credentials")
    staff_id, centre_id, roles = claims.get("staff_id"), claims.get("centre_id"), claims.get("roles")
    if not isinstance(staff_id, str) or not staff_id or not isinstance(centre_id, str) or not centre_id:
        raise HTTPException(status_code=403, detail="Centre staff identity is incomplete")
    if not isinstance(roles, list) or not all(isinstance(role, str) for role in roles):
        raise HTTPException(status_code=403, detail="Centre staff roles are invalid")
    return {"staff_id": staff_id, "centre_id": centre_id, "roles": roles}


def require_role(staff: dict, *roles: str) -> dict:
    if not any(role in staff["roles"] for role in roles):
        raise HTTPException(status_code=403, detail="Insufficient centre staff permissions")
    return staff
