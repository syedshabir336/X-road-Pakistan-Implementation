import hmac
import json
import os

from fastapi import Header, HTTPException


def require_centre_staff(authorization: str | None = Header(default=None)) -> dict:
    """Authenticate a demo centre operator using an operator-provisioned API key."""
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
