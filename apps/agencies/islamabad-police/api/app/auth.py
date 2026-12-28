import os
from typing import Any
import jwt
from fastapi import Depends, Header, HTTPException
from jwt import PyJWKClient

ISSUER = os.getenv("ISLAMABAD_POLICE_OIDC_ISSUER", "")
AUDIENCE = os.getenv("ISLAMABAD_POLICE_OIDC_AUDIENCE", "islamabad-police-api")
JWKS_URL = os.getenv("ISLAMABAD_POLICE_OIDC_JWKS_URL", "")
_jwks = PyJWKClient(JWKS_URL, cache_keys=True) if JWKS_URL else None


def current_principal(authorization: str | None = Header(default=None)) -> dict[str, Any]:
    # Fail closed: there is no local/demo token or header-based identity mode.
    if not (ISSUER and _jwks and authorization and authorization.startswith("Bearer ")):
        raise HTTPException(status_code=503, detail="Agency OIDC validation is not configured.")
    try:
        token = authorization.removeprefix("Bearer ")
        signing_key = _jwks.get_signing_key_from_jwt(token).key
        claims = jwt.decode(
            token, signing_key, algorithms=["RS256"], issuer=ISSUER, audience=AUDIENCE,
            options={"require": ["exp", "iat", "sub", "iss", "aud"]},
        )
        roles = claims.get("roles", [])
        units = claims.get("org_units", [])
        if (not isinstance(claims.get("sub"), str) or not claims["sub"]
                or not isinstance(roles, list) or not all(isinstance(role, str) for role in roles)
                or not isinstance(units, list) or not all(isinstance(unit, str) for unit in units)):
            raise ValueError("Invalid identity or scope claims")
        if claims.get("agency") != "ISLAMABAD_POLICE":
            raise ValueError("Wrong agency claim")
        agency_intake = claims.get("agency_intake", False)
        if not isinstance(agency_intake, bool):
            raise ValueError("Invalid agency intake scope claim")
        return {"subject": claims["sub"], "roles": roles,
                "org_units": units, "agency": claims["agency"],
                "agency_intake": agency_intake}
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Bearer token validation failed.") from exc


def require_role(*allowed: str):
    def dependency(principal: dict[str, Any] = Depends(current_principal)) -> dict[str, Any]:
        if not set(principal["roles"]).intersection(allowed):
            raise HTTPException(status_code=403, detail="Required role is missing.")
        return principal
    return dependency
