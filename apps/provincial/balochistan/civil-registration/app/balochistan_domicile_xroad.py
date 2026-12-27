"""Protected X-Road verification operation for HEC scholarship eligibility."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .balochistan_civil_main import get_db, security_event, xroad_client_dependency
from .balochistan_domicile_models import DomicileApplication

router = APIRouter()


class HECVerifyRequest(BaseModel):
    certificate_type: str = Field(pattern="^(LOCAL|DOMICILE)$")
    certificate_number: str = Field(min_length=5, max_length=48)
    cnic_last4: str = Field(pattern="^[0-9]{4}$")
    consent_reference: str = Field(min_length=12, max_length=100)


@router.post("/api/v1/balochistan/domicile/xroad/verify", tags=["xroad-domicile-verification"])
def verify_for_hec(payload: HECVerifyRequest, _consumer: str = Depends(xroad_client_dependency), db: Session = Depends(get_db)):
    """Return only a match/validity result and authoritative geography; never identity data."""
    security_event(db, f"xroad:{_consumer}", "HEC_DOMICILE_VERIFICATION_REQUEST", "HEC scholarship eligibility",\n                   f"certificate_type={payload.certificate_type}; consent_reference={payload.consent_reference}")\n    record = db.scalar(select(DomicileApplication).where(
        DomicileApplication.certificate_number == payload.certificate_number,
        DomicileApplication.cnic_last4 == payload.cnic_last4,
        DomicileApplication.certificate_type == payload.certificate_type,
    ))
    if record is None or record.status != "CERTIFICATE_ISSUED":
        return {"verified": False, "status": "NOT_VALID"}
    now = datetime.now(timezone.utc)
    expiry = record.expires_at
    if expiry and expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    if record.revoked_at:
        return {"verified": False, "status": "REVOKED"}
    if expiry and expiry <= now:
        return {"verified": False, "status": "EXPIRED"}
    return {
        "verified": True, "status": "VALID", "province": "BALOCHISTAN",
        "district_code": record.district_code, "certificate_type": record.certificate_type,
        "verification_reference": record.application_number,
    }
