import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .database import Base, engine, get_db
from .models import Citizen
from .schemas import CitizenOut, IdentityVerifyRequest, IdentityVerifyResponse
from .seed import seed_database
from .xroad_client import XRoadNotConfigured, XRoadUpstreamError, list_balochistan_offices_via_xroad, verify_identity_via_xroad
from .xroad_openapi import XROAD_OPENAPI


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    with Session(engine) as db:
        seed_database(db)
    yield


app = FastAPI(
    title="Pakistan Digital Government — Synthetic NADRA Service",
    version="0.1.0",
    description=(
        "Independent citizen-led proof of concept using fictional identity data. "
        "Not sponsored by or affiliated with any government entity and not connected "
        "to official records."
    ),
    lifespan=lifespan,
)


@app.get("/xroad/openapi.json", include_in_schema=False)
def xroad_openapi_description():
    """OpenAPI 3 description intended for import by the provider Security Server."""
    return JSONResponse(content=XROAD_OPENAPI)


@app.get("/health", tags=["operations"])
def health():
    return {"status": "ok", "service": "synthetic-nadra", "data_classification": "SYNTHETIC"}


@app.get("/health/ready", tags=["operations"])
def readiness(db: Session = Depends(get_db)):
    """Check that the API can reach its configured database."""
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database is not ready") from exc
    return {"status": "ready", "database": "reachable", "data_classification": "SYNTHETIC"}


@app.get("/api/v1/federal/xroad/status", tags=["federal-consumer"])
def xroad_configuration_status():
    """Report local configuration presence without exposing URLs, credentials, or secrets."""
    configured = bool(
        os.getenv("XROAD_CLIENT_ID", "").strip()
        and os.getenv("XROAD_NADRA_VERIFY_URL", "").strip()
    )
    return {
        "configured": configured,
        "mode": "xroad" if configured else "disabled",
        "message": (
            "X-Road client settings are present; connectivity and access rights are not verified."
            if configured
            else "Set XROAD_CLIENT_ID and XROAD_NADRA_VERIFY_URL after configuring the consumer Security Server."
        ),
    }


@app.get("/api/v1/federal/balochistan/xroad/status", tags=["federal-consumer"])
def balochistan_xroad_configuration_status():
    configured = bool(
        os.getenv("XROAD_CLIENT_ID", "").strip()
        and os.getenv("XROAD_BALOCHISTAN_OFFICES_URL", "").strip()
    )
    return {
        "configured": configured,
        "mode": "xroad" if configured else "disabled",
        "message": (
            "Balochistan X-Road consumer settings are present; connectivity and access rights are not verified."
            if configured
            else "Set XROAD_CLIENT_ID and XROAD_BALOCHISTAN_OFFICES_URL after configuring the consumer Security Server."
        ),
    }


@app.get("/api/v1/federal/balochistan/local-government-offices", response_model=list[dict], tags=["federal-consumer"])
def list_balochistan_offices_through_xroad(
    office_type: str | None = Query(default=None, pattern="^(MUNICIPAL_CORPORATION|MUNICIPAL_COMMITTEE|TOWN_COMMITTEE|DISTRICT_COUNCIL)$"),
    district_code: str | None = None,
):
    """Read the provider directory through this member's consumer Security Server."""
    try:
        return list_balochistan_offices_via_xroad(office_type=office_type, district_code=district_code)
    except XRoadNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except XRoadUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/v1/citizens", response_model=list[CitizenOut], tags=["citizens"])
def search_citizens(
    name: str | None = None,
    province: str | None = None,
    district: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    stmt = select(Citizen)
    if name:
        stmt = stmt.where(Citizen.full_name.ilike(f"%{name}%"))
    if province:
        stmt = stmt.where(Citizen.province.ilike(province))
    if district:
        stmt = stmt.where(Citizen.district.ilike(f"%{district}%"))
    return list(db.scalars(stmt.order_by(Citizen.citizen_id).limit(limit)).all())


@app.get("/api/v1/citizens/{citizen_id}", response_model=CitizenOut, tags=["citizens"])
def get_citizen(citizen_id: str, db: Session = Depends(get_db)):
    citizen = db.get(Citizen, citizen_id)
    if not citizen:
        raise HTTPException(status_code=404, detail="Synthetic citizen record not found")
    return citizen


@app.post("/api/v1/identity/verify", response_model=IdentityVerifyResponse, tags=["identity"])
def verify_identity(payload: IdentityVerifyRequest, db: Session = Depends(get_db)):
    # This endpoint verifies only identifiers in this local synthetic dataset.
    citizen = db.scalar(select(Citizen).where(Citizen.cnic == payload.cnic))
    if not citizen:
        return IdentityVerifyResponse(
            verified=False, identity_status="NOT_FOUND",
            message="Identifier not found in synthetic demonstration records.",
        )
    return IdentityVerifyResponse(
        verified=citizen.identity_status == "ACTIVE",
        citizen_id=citizen.citizen_id,
        identity_status=citizen.identity_status,
        message="Matched synthetic demonstration record.",
    )


@app.post(
    "/api/v1/federal/identity/verify",
    response_model=IdentityVerifyResponse,
    tags=["federal-consumer"],
)
def verify_identity_through_xroad(payload: IdentityVerifyRequest):
    """Consumer-side demo route; sends the request through the configured X-Road Security Server."""
    try:
        return verify_identity_via_xroad(payload)
    except XRoadNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except XRoadUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/v1/families/{family_id}", response_model=list[CitizenOut], tags=["families"])
def get_family(family_id: str, db: Session = Depends(get_db)):
    return list(db.scalars(
        select(Citizen).where(Citizen.family_id == family_id).order_by(Citizen.citizen_id)
    ).all())
