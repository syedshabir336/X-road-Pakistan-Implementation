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
    identity_subject_ref: str = Field(min_length=8, max_length=128)
    consent_reference: str = Field(min_length=12, max_length=100)


@router.post("/api/v1/balochistan/domicile/xroad/verify", tags=["xroad-domicile-verification"])
def verify_for_hec(payload: HECVerifyRequest, _consumer: str = Depends(xroad_client_dependency), db: Session = Depends(get_db)):
    """Return only a match/validity result and authoritative geography; never identity data."""
    security_event(
        db, f"xroad:{_consumer}", "HEC_DOMICILE_VERIFICATION_REQUEST",
        "HEC scholarship eligibility",
        f"certificate_type={payload.certificate_type}; consent_reference={payload.consent_reference}",
    )
    record = db.scalar(select(DomicileApplication).where(
        DomicileApplication.certificate_number == payload.certificate_number,
        DomicileApplication.identity_verification_ref == payload.identity_subject_ref,
        DomicileApplication.certificate_type == payload.certificate_type,
    ))
    if record is None or record.status != "CERTIFICATE_ISSUED":
        db.commit()
        return {"verified": False, "status": "NOT_VALID"}
    now = datetime.now(timezone.utc)
    expiry = record.expires_at
    if expiry and expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    if record.revoked_at:
        db.commit()
        return {"verified": False, "status": "REVOKED"}
    if expiry and expiry <= now:
        db.commit()
        return {"verified": False, "status": "EXPIRED"}
    db.commit()
    return {
        "verified": True, "status": "VALID", "province": "BALOCHISTAN",
        "district_code": record.district_code, "certificate_type": record.certificate_type,
        "verification_reference": record.application_number,
    }
