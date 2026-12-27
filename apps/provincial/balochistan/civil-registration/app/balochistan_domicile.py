import hashlib
import json
import secrets
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .balochistan_civil_main import authenticated_user, get_db, has_role
from .balochistan_domicile_models import DomicileApplication, DomicileApplicationAudit

router = APIRouter(prefix="/api/v1/balochistan/domicile", tags=["domicile-certificates"])

class ApplicationIn(BaseModel):
    certificate_type: str = Field(pattern="^(LOCAL|DOMICILE)$")
    applicant_name: str = Field(min_length=2, max_length=160)
    cnic_last4: str = Field(pattern="^[0-9]{4}$")
    identity_verification_ref: str = Field(min_length=8, max_length=160)
    district_code: str = Field(min_length=2, max_length=24)
    tehsil_or_town: str = Field(min_length=2, max_length=100)
    permanent_address: str = Field(min_length=5, max_length=1000)
    current_address: str = Field(min_length=5, max_length=1000)
    document_references: list[str] = Field(min_length=1, max_length=20)
    policy_version: str = Field(min_length=1, max_length=40)

class WorkflowIn(BaseModel):
    action: str = Field(pattern="^(START_REVIEW|FIELD_VERIFY|APPROVE|REJECT|ISSUE|REVOKE)$")
    note: str | None = Field(default=None, min_length=3, max_length=2000)
    expires_at: datetime | None = None

class ApplicationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    application_id: str
    application_number: str
    certificate_type: str
    applicant_name: str
    cnic_last4: str
    district_code: str
    tehsil_or_town: str
    status: str
    policy_version: str
    verified_by: str | None
    approved_by: str | None
    rejection_reason: str | None
    certificate_number: str | None
    issued_at: datetime | None
    expires_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime
    updated_at: datetime

def _audit(db, record, actor, action, previous, note=None):
    db.add(DomicileApplicationAudit(
        audit_id=str(uuid4()), application_id=record.application_id,
        previous_status=previous, new_status=record.status, actor=actor,
        action=action, note=note,
    ))

def _scope(record, user):
    roles = set(user.get("roles", []))
    if "PROVINCIAL_ADMIN" in roles:
        return
    if "DISTRICT_ADMIN" in roles:
        if user.get("district_code") != record.district_code:
            raise HTTPException(status_code=403, detail="Application is outside your district.")
        return
    if user.get("subject") == record.applicant_subject:
        return
    raise HTTPException(status_code=403, detail="Not authorised for this application.")

@router.post("/applications", response_model=ApplicationOut, status_code=201)
def submit(payload: ApplicationIn, user: dict = Depends(authenticated_user), db: Session = Depends(get_db)):
    if has_role(user, "AUDITOR", "OBSERVER", "SECURITY_OFFICER") or not user.get("user_id") or not user.get("subject"):
        raise HTTPException(status_code=403, detail="A citizen identity is required to submit an application.")
    if has_role(user, "DISTRICT_ADMIN") and user.get("district_code") != payload.district_code:
        raise HTTPException(status_code=403, detail="You may only submit applications in your district.")
    if any("://" in ref or len(ref.strip()) < 8 for ref in payload.document_references):
        raise HTTPException(status_code=422, detail="Use opaque encrypted-vault document references, not URLs.")
    application_data = payload.model_dump()
    application_data["document_references"] = json.dumps(payload.document_references)
    record = DomicileApplication(
        application_id=str(uuid4()),
        application_number=f"BA-DOM-{payload.certificate_type}-{uuid4().hex[:10].upper()}",
        applicant_subject=user["subject"], status="SUBMITTED",
        **application_data,
    )
    db.add(record)
    _audit(db, record, user["subject"], "SUBMITTED", None, "Application received.")
    db.commit()
    db.refresh(record)
    return record

@router.get("/applications", response_model=list[ApplicationOut])
def list_applications(status: str | None = None, district_code: str | None = None,
    limit: int = Query(default=50, ge=1, le=200), user: dict = Depends(authenticated_user), db: Session = Depends(get_db)):
    stmt = select(DomicileApplication).order_by(DomicileApplication.created_at.desc())
    roles = set(user.get("roles", []))
    if "PROVINCIAL_ADMIN" not in roles:
        if "DISTRICT_ADMIN" in roles:
            stmt = stmt.where(DomicileApplication.district_code == user.get("district_code"))
        else:
            stmt = stmt.where(DomicileApplication.applicant_subject == user.get("subject"))
    if status:
        stmt = stmt.where(DomicileApplication.status == status)
    if district_code and "PROVINCIAL_ADMIN" in roles:
        stmt = stmt.where(DomicileApplication.district_code == district_code)
    return list(db.scalars(stmt.limit(limit)).all())

@router.get("/applications/{application_id}", response_model=ApplicationOut)
def get_application(application_id: str, user: dict = Depends(authenticated_user), db: Session = Depends(get_db)):
    record = db.get(DomicileApplication, application_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Application not found.")
    _scope(record, user)
    return record

@router.post("/applications/{application_id}/workflow")
def workflow(application_id: str, payload: WorkflowIn, user: dict = Depends(authenticated_user), db: Session = Depends(get_db)):
    record = db.get(DomicileApplication, application_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Application not found.")
    _scope(record, user)
    if user.get("subject") == record.applicant_subject:
        raise HTTPException(status_code=403, detail="Applicants cannot review or decide their own applications.")
    roles = set(user.get("roles", []))
    if payload.action == "START_REVIEW" and not roles & {"DISTRICT_ADMIN", "PROVINCIAL_ADMIN"}:
        raise HTTPException(status_code=403, detail="District authority role required.")
    if payload.action in {"FIELD_VERIFY", "APPROVE", "REJECT", "ISSUE"} and "DISTRICT_ADMIN" not in roles:
        raise HTTPException(status_code=403, detail="Only the assigned district authority may perform this action.")
    if payload.action == "REVOKE" and not roles & {"DISTRICT_ADMIN", "PROVINCIAL_ADMIN"}:
        raise HTTPException(status_code=403, detail="District or provincial authority role required.")
    transitions = {
        ("SUBMITTED", "START_REVIEW"): "UNDER_REVIEW",
        ("UNDER_REVIEW", "FIELD_VERIFY"): "FIELD_VERIFIED",
        ("FIELD_VERIFIED", "APPROVE"): "APPROVED",
        ("FIELD_VERIFIED", "REJECT"): "REJECTED",
        ("APPROVED", "ISSUE"): "CERTIFICATE_ISSUED",
        ("CERTIFICATE_ISSUED", "REVOKE"): "REVOKED",
    }
    target = transitions.get((record.status, payload.action))
    if target is None:
        raise HTTPException(status_code=409, detail="Invalid workflow transition.")
    raw_token = None
    if payload.action == "FIELD_VERIFY":
        if not payload.note:
            raise HTTPException(status_code=422, detail="Field-verification findings are required.")
        record.verified_by = user["subject"]
    if payload.action == "APPROVE":
        if record.verified_by == user["subject"]:
            raise HTTPException(status_code=403, detail="Verifier and approving officer must be different people.")
        record.approved_by = user["subject"]
    if payload.action == "REJECT":
        if not payload.note:
            raise HTTPException(status_code=422, detail="A reason for rejection is required.")
        record.rejection_reason = payload.note
    if payload.action == "ISSUE":
        if record.approved_by == user["subject"] or record.verified_by == user["subject"]:
            raise HTTPException(status_code=403, detail="The issuer must be different from both verifier and approving officer.")
        expiry = payload.expires_at
        if expiry and expiry.tzinfo is None:
            expiry = expiry.replace(tzinfo=timezone.utc)
        if expiry and expiry <= datetime.now(timezone.utc):
            raise HTTPException(status_code=422, detail="Expiry must be in the future.")
        record.certificate_number = f"BA-{record.certificate_type}-{uuid4().hex[:12].upper()}"
        raw_token = secrets.token_urlsafe(32)
        record.verification_token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
        record.issued_at = datetime.now(timezone.utc)
        record.expires_at = expiry
    if payload.action == "REVOKE":
        if not payload.note:
            raise HTTPException(status_code=422, detail="A revocation reason is required.")
        record.revoked_at = datetime.now(timezone.utc)
    previous = record.status
    record.status = target
    _audit(db, record, user["subject"], payload.action, previous, payload.note)
    db.commit()
    db.refresh(record)
    result = ApplicationOut.model_validate(record).model_dump()
    if raw_token:
        result["verification_token"] = raw_token
        result["verification_path"] = f"/api/v1/balochistan/domicile/verify/{raw_token}"
    return result

@router.get("/applications/{application_id}/history")
def history(application_id: str, user: dict = Depends(authenticated_user), db: Session = Depends(get_db)):
    record = db.get(DomicileApplication, application_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Application not found.")
    _scope(record, user)
    events = db.scalars(select(DomicileApplicationAudit).where(
        DomicileApplicationAudit.application_id == application_id
    ).order_by(DomicileApplicationAudit.occurred_at))
    return [{"action": e.action, "actor": e.actor, "previous_status": e.previous_status,
             "new_status": e.new_status, "note": e.note, "occurred_at": e.occurred_at} for e in events]

@router.get("/verify/{token}")
def verify(token: str, db: Session = Depends(get_db)):
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    record = db.scalar(select(DomicileApplication).where(DomicileApplication.verification_token_hash == token_hash))
    if record is None:
        return {"status": "NOT_VALID"}
    now = datetime.now(timezone.utc)
    expiry = record.expires_at
    if expiry and expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    state = "REVOKED" if record.revoked_at else "EXPIRED" if expiry and expiry <= now else "VALID"
    return {"certificate_number": record.certificate_number, "certificate_type": record.certificate_type,
            "district_code": record.district_code, "status": state,
            "issued_at": record.issued_at, "expires_at": record.expires_at}
