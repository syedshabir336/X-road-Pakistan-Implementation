import base64
import json
import os
import urllib.parse
import urllib.request
import jwt

from fastapi import FastAPI, HTTPException, Query, Header, Depends

from .schemas import IdentityVerifyRequest, IdentityVerifyResponse
from .xroad_client import (
    XRoadNotConfigured, XRoadUpstreamError,
    list_balochistan_offices_via_xroad, verify_identity_via_xroad,
)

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



def require_identity_verifier(authorization: str | None = Header(default=None)):
    if not OIDC_REQUIRED: return True
    if not authorization or not authorization.startswith("Bearer "): raise HTTPException(status_code=401, detail="OIDC bearer token required")
    try:
        raw = authorization[7:]
        key = OIDC_JWKS.get_signing_key_from_jwt(raw).key
        claims = jwt.decode(raw, key, algorithms=["RS256"], issuer=OIDC_ISSUER, audience=OIDC_AUDIENCE, options={"require": ["exp", "iat", "sub", "iss", "aud"]})
        if not oidc_session_is_active(raw): raise ValueError("Inactive OIDC session")
    except Exception as exc:
        raise HTTPException(status_code=401, detail="OIDC access token validation failed") from exc
    if not set(claims.get("roles", [])).intersection({"IDENTITY_VERIFIER", "NADRA_ADMIN"}):
        raise HTTPException(status_code=403, detail="Identity verification role required")
    return claims

app = FastAPI(
    title="Federal X-Road Interoperability Consumer",
    version="0.1.0",
    description="Independent federal consumer gateway for approved X-Road services. Synthetic demonstration only.",
)

@app.get("/health")
def health():
    return {"status": "ok", "service": "federal-xroad-consumer", "data_classification": "SYNTHETIC"}

@app.get("/health/ready")
def readiness():
    configured = bool(os.getenv("XROAD_CLIENT_ID", "").strip())
    return {"status": "ready" if configured else "degraded", "xroad_client_configured": configured}

@app.get("/api/v1/federal/xroad/status")
def xroad_configuration_status():
    configured = bool(os.getenv("XROAD_CLIENT_ID", "").strip() and os.getenv("XROAD_NADRA_VERIFY_URL", "").strip())
    return {
        "configured": configured,
        "mode": "xroad" if configured else "disabled",
        "message": "X-Road settings are present; connectivity and access rights are not verified." if configured
        else "Set XROAD_CLIENT_ID and XROAD_NADRA_VERIFY_URL after configuring the consumer Security Server.",
    }

@app.get("/api/v1/federal/balochistan/xroad/status")
def balochistan_xroad_configuration_status():
    configured = bool(os.getenv("XROAD_CLIENT_ID", "").strip() and os.getenv("XROAD_BALOCHISTAN_OFFICES_URL", "").strip())
    return {
        "configured": configured,
        "mode": "xroad" if configured else "disabled",
        "message": "Balochistan X-Road settings are present; connectivity and access rights are not verified." if configured
        else "Set XROAD_CLIENT_ID and XROAD_BALOCHISTAN_OFFICES_URL after configuring the consumer Security Server.",
    }

@app.get("/api/v1/federal/balochistan/local-government-offices", response_model=list[dict])
def list_balochistan_offices(
    office_type: str | None = Query(default=None, pattern="^(MUNICIPAL_CORPORATION|MUNICIPAL_COMMITTEE|TOWN_COMMITTEE|DISTRICT_COUNCIL)$"),
    district_code: str | None = None,
):
    try:
        return list_balochistan_offices_via_xroad(office_type=office_type, district_code=district_code)
    except XRoadNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except XRoadUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

@app.post("/api/v1/federal/identity/verify", response_model=IdentityVerifyResponse)
def verify_identity(payload: IdentityVerifyRequest, _actor=Depends(require_identity_verifier)):
    try:
        return verify_identity_via_xroad(payload)
    except XRoadNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except XRoadUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
