import os

from fastapi import FastAPI, HTTPException, Query

from .schemas import IdentityVerifyRequest, IdentityVerifyResponse
from .xroad_client import (
    XRoadNotConfigured, XRoadUpstreamError,
    list_balochistan_offices_via_xroad, verify_identity_via_xroad,
)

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
def verify_identity(payload: IdentityVerifyRequest):
    try:
        return verify_identity_via_xroad(payload)
    except XRoadNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except XRoadUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
