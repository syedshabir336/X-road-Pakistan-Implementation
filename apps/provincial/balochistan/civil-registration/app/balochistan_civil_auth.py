import base64
import urllib.parse
import urllib.request
import hashlib
import hmac
import json
import os
import secrets
import time
import jwt

PASSWORD_ITERATIONS = 310_000
TOKEN_ISSUER = "balochistan-civil-demo"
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




def _enc(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _dec(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def hash_password(password: str) -> dict[str, str]:
    if len(password) < 12:
        raise ValueError("Passwords must contain at least 12 characters.")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PASSWORD_ITERATIONS)
    return {"password_salt": salt.hex(), "password_hash": digest.hex()}


def verify_password(password: str, user: dict) -> bool:
    try:
        salt, expected = bytes.fromhex(user["password_salt"]), bytes.fromhex(user["password_hash"])
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PASSWORD_ITERATIONS)
    except (KeyError, TypeError, ValueError):
        return False
    return hmac.compare_digest(actual, expected)


def hash_api_key(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def generate_api_key() -> str:
    return "bcl_" + secrets.token_urlsafe(36)


def _key() -> bytes:
    secret = os.getenv("BALOCHISTAN_CIVIL_AUTH_SECRET", "")
    if len(secret.encode()) < 32:
        raise RuntimeError("BALOCHISTAN_CIVIL_AUTH_SECRET must contain at least 32 bytes.")
    return secret.encode()


def issue_access_token(user: dict, ttl_seconds: int = 900, now: int | None = None) -> str:
    issued = int(time.time()) if now is None else int(now)
    roles = user.get("roles")
    if not roles and user.get("role"):
        roles = [user["role"]]
    claims = {
        "iss": TOKEN_ISSUER,
        "sub": user.get("user_id") or user["subject"],
        "subject": user["subject"],
        "roles": sorted(set(roles or [])),
        "district_code": user.get("district_code"),
        "office_code": user.get("office_code"),
        "iat": issued,
        "exp": issued + ttl_seconds,
        "jti": secrets.token_urlsafe(12),
    }
    body = _enc(json.dumps(claims, separators=(",", ":"), sort_keys=True).encode())
    signature = hmac.new(_key(), body.encode("ascii"), hashlib.sha256).digest()
    return body + "." + _enc(signature)


def verify_access_token(token: str, now: int | None = None) -> dict | None:
    if OIDC_REQUIRED:
        try:
            key = OIDC_JWKS.get_signing_key_from_jwt(token).key
            claims = jwt.decode(token, key, algorithms=["RS256"], issuer=OIDC_ISSUER, audience=OIDC_AUDIENCE, options={"require": ["exp", "iat", "sub", "iss", "aud"]})
            if not oidc_session_is_active(token):
                return None
            roles = claims.get("roles", [])
            if not isinstance(roles, list) or not all(isinstance(role, str) for role in roles): return None
            user_id = claims.get("civil_user_id") or claims.get("user_id")
            subject = claims.get("civil_subject") or claims["sub"]
            if user_id is not None and (not isinstance(user_id, str) or not user_id): return None
            if not isinstance(subject, str) or not subject: return None
            return {"user_id": user_id, "subject": subject, "roles": roles, "district_code": claims.get("district_code"), "office_code": claims.get("office_code")}
        except Exception:
            return None
    try:
        body, signature = token.split(".", 1)
        expected = hmac.new(_key(), body.encode("ascii"), hashlib.sha256).digest()
        if not hmac.compare_digest(expected, _dec(signature)):
            return None
        claims = json.loads(_dec(body))
        if not isinstance(claims, dict):
            return None
        current = int(time.time()) if now is None else int(now)
        roles = claims.get("roles", [])
        if not roles and claims.get("role"):
            roles = [claims["role"]]
        if (
            not isinstance(claims, dict)
            or claims.get("iss") != TOKEN_ISSUER
            or not isinstance(claims.get("sub"), str) or not claims["sub"]
            or not isinstance(claims.get("subject"), str) or not claims["subject"]
            or not isinstance(roles, list) or not all(isinstance(role, str) for role in roles)
            or not isinstance(claims.get("iat"), int) or not isinstance(claims.get("exp"), int)
            or claims["iat"] > current + 30 or claims["exp"] <= current
            or claims["exp"] <= claims["iat"]
        ):
            return None
        return {
            "user_id": claims["sub"],
            "subject": claims["subject"],
            "roles": roles,
            "district_code": claims.get("district_code"),
            "office_code": claims.get("office_code"),
        }
    except (ValueError, TypeError, KeyError, json.JSONDecodeError, RuntimeError):
        return None
