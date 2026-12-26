import base64, hashlib, hmac, json, os, secrets, time

PASSWORD_ITERATIONS = 310_000
TOKEN_ISSUER = "balochistan-civil-demo"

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

def _key() -> bytes:
    secret = os.getenv("BALOCHISTAN_CIVIL_AUTH_SECRET", "")
    if len(secret.encode()) < 32:
        raise RuntimeError("BALOCHISTAN_CIVIL_AUTH_SECRET must contain at least 32 bytes.")
    return secret.encode()

def issue_access_token(user: dict, ttl_seconds: int = 900, now: int | None = None) -> str:
    issued = int(time.time()) if now is None else int(now)
    claims = {"iss": TOKEN_ISSUER, "sub": user["subject"], "role": user["role"],
              "district_code": user.get("district_code"), "office_code": user.get("office_code"),
              "iat": issued, "exp": issued + ttl_seconds, "jti": secrets.token_urlsafe(12)}
    body = _enc(json.dumps(claims, separators=(",", ":"), sort_keys=True).encode())
    signature = hmac.new(_key(), body.encode("ascii"), hashlib.sha256).digest()
    return body + "." + _enc(signature)

def verify_access_token(token: str, now: int | None = None) -> dict | None:
    try:
        body, signature = token.split(".", 1)
        expected = hmac.new(_key(), body.encode("ascii"), hashlib.sha256).digest()
        if not hmac.compare_digest(expected, _dec(signature)):
            return None
        claims = json.loads(_dec(body))
        current = int(time.time()) if now is None else int(now)
        if (not isinstance(claims, dict) or claims.get("iss") != TOKEN_ISSUER
            or not isinstance(claims.get("sub"), str) or not claims["sub"]
            or not isinstance(claims.get("role"), str)
            or not isinstance(claims.get("iat"), int) or not isinstance(claims.get("exp"), int)
            or claims["iat"] > current + 30 or claims["exp"] <= current
            or claims["exp"] <= claims["iat"]):
            return None
        return {"subject": claims["sub"], "role": claims["role"],
                "district_code": claims.get("district_code"), "office_code": claims.get("office_code")}
    except (ValueError, TypeError, KeyError, json.JSONDecodeError, RuntimeError):
        return None
