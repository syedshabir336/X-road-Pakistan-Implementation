"""HEC scholarship announcements and province/district eligibility via X-Road.

Synthetic demonstrator. Provincial certificate data remains authoritative at source.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey, String, Text, UniqueConstraint, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.main import Actor, AuditEvent, Base, Student, audit, db_session, require

router = APIRouter(prefix="/api/v1/education/hec/scholarships", tags=["hec-scholarships"])


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

PROVINCES = {"BALOCHISTAN", "PUNJAB", "SINDH", "KHYBER_PAKHTUNKHWA", "ISLAMABAD_CAPITAL_TERRITORY", "GILGIT_BALTISTAN", "AZAD_JAMMU_KASHMIR"}
CERTIFICATE_TYPES = {"LOCAL", "DOMICILE"}


class ScholarshipAnnouncement(Base):
    __tablename__ = "education_hec_scholarship_announcements"
    scholarship_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    eligibility_summary: Mapped[str] = mapped_column(Text, default="")
    closes_at: Mapped[datetime] = mapped_column()
    eligible_provinces_json: Mapped[str] = mapped_column(Text, default="[]")
    eligible_district_codes_json: Mapped[str] = mapped_column(Text, default="[]")
    accepted_certificate_types_json: Mapped[str] = mapped_column(Text, default='["LOCAL"]')
    status: Mapped[str] = mapped_column(String(16), default="DRAFT", index=True)
    created_by: Mapped[str] = mapped_column(String(80))
    published_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))


class ScholarshipApplication(Base):
    __tablename__ = "education_hec_scholarship_applications"
    __table_args__ = (UniqueConstraint("scholarship_id", "student_ref", name="uq_hec_scholarship_student"),)
    application_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    scholarship_id: Mapped[str] = mapped_column(ForeignKey("education_hec_scholarship_announcements.scholarship_id"), index=True)
    student_ref: Mapped[str] = mapped_column(ForeignKey("education_students.student_ref"), index=True)
    certificate_type: Mapped[str] = mapped_column(String(16))
    issuing_province: Mapped[str] = mapped_column(String(40))
    verified_province: Mapped[str | None] = mapped_column(String(40), nullable=True)
    verified_district_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(24), default="PENDING")
    eligibility_status: Mapped[str] = mapped_column(String(24), default="PENDING", index=True)
    eligibility_reason: Mapped[str] = mapped_column(String(500), default="")
    consent_reference: Mapped[str] = mapped_column(String(100))
    provider_reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))


class ScholarshipCreate(BaseModel):
    title: str = Field(min_length=4, max_length=200)
    description: str = Field(min_length=10, max_length=8000)
    eligibility_summary: str = Field(default="", max_length=3000)
    closes_at: datetime
    eligible_provinces: list[str] = Field(default_factory=list, max_length=7)
    eligible_district_codes: list[str] = Field(default_factory=list, max_length=250)
    accepted_certificate_types: list[str] = Field(default_factory=lambda: ["LOCAL"], min_length=1, max_length=2)


class ScholarshipApply(BaseModel):
    certificate_type: str = Field(pattern="^(LOCAL|DOMICILE)$")
    certificate_number: str = Field(min_length=5, max_length=48)
    issuing_province: str = Field(pattern="^(BALOCHISTAN|PUNJAB|SINDH|KHYBER_PAKHTUNKHWA|ISLAMABAD_CAPITAL_TERRITORY|GILGIT_BALTISTAN|AZAD_JAMMU_KASHMIR)$")
    consent: bool
    consent_reference: str = Field(min_length=12, max_length=100)


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _json_list(value: str) -> list[str]:
    try:
        result = json.loads(value)
        return result if isinstance(result, list) else []
    except (TypeError, json.JSONDecodeError):
        return []


def _announcement(row: ScholarshipAnnouncement) -> dict:
    return {
        "scholarship_id": row.scholarship_id, "title": row.title,
        "description": row.description, "eligibility_summary": row.eligibility_summary,
        "closes_at": row.closes_at, "eligible_provinces": _json_list(row.eligible_provinces_json),
        "eligible_district_codes": _json_list(row.eligible_district_codes_json),
        "accepted_certificate_types": _json_list(row.accepted_certificate_types_json),
        "status": row.status, "published_at": row.published_at, "created_at": row.created_at,
    }


def _application(row: ScholarshipApplication) -> dict:
    return {
        "application_id": row.application_id, "scholarship_id": row.scholarship_id,
        "student_ref": row.student_ref, "certificate_type": row.certificate_type,
        "issuing_province": row.issuing_province, "verified_province": row.verified_province,
        "verified_district_code": row.verified_district_code,
        "verification_status": row.verification_status, "eligibility_status": row.eligibility_status,
        "eligibility_reason": row.eligibility_reason, "created_at": row.created_at,
    }


def _verify_with_province(province: str, payload: ScholarshipApply, identity_subject_ref: str) -> dict:
    """Call the configured provincial provider through the X-Road client endpoint.

    The X-Road Security Server URL and consumer subsystem identity are operator
    configuration. Missing configuration or provider failure always fails closed.
    """
    try:
        providers = json.loads(os.getenv("HEC_DOMICILE_XROAD_PROVIDERS", "{}"))
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=503, detail="Provincial verification configuration is invalid.") from exc
    provider = providers.get(province) if isinstance(providers, dict) else None
    if not isinstance(provider, dict) or not provider.get("url") or not provider.get("client_id"):
        raise HTTPException(status_code=503, detail=f"No trusted X-Road domicile provider is configured for {province}.")
    parsed_url = urllib.parse.urlparse(provider["url"])
    if parsed_url.scheme != "https" or not parsed_url.netloc:
        raise HTTPException(status_code=503, detail="Provincial X-Road provider must use a configured HTTPS endpoint.")
    body = json.dumps({
        "certificate_type": payload.certificate_type,
        "certificate_number": payload.certificate_number,
        "identity_subject_ref": identity_subject_ref,
        "consent_reference": payload.consent_reference,
    }).encode("utf-8")
    request = urllib.request.Request(
        provider["url"], data=body, method="POST",
        headers={"Content-Type": "application/json", "Accept": "application/json",
                 "X-Road-Client": provider["client_id"]},
    )
    try:
        opener = urllib.request.build_opener(_NoRedirect)
        with opener.open(request, timeout=5) as response:
            if response.status != 200 or response.headers.get("Content-Type", "").split(";", 1)[0] != "application/json":
                raise HTTPException(status_code=503, detail="Provincial verification provider returned an invalid response.")
            raw = response.read(32769)
            if len(raw) > 32768:
                raise HTTPException(status_code=503, detail="Provincial verification response exceeded the allowed size.")
            result = json.loads(raw.decode("utf-8"))
    except HTTPException:
        raise
    except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=503, detail="Provincial certificate verification is unavailable; application was not assessed.") from exc
    if not isinstance(result, dict):
        raise HTTPException(status_code=503, detail="Provincial verification provider returned an invalid payload.")
    return result


@router.post("", status_code=201)
def create_scholarship(payload: ScholarshipCreate, actor: Actor = Depends(require("HEC_OFFICER")), db: Session = Depends(db_session)):
    now = datetime.now(timezone.utc)
    closes_at = payload.closes_at.replace(tzinfo=timezone.utc) if payload.closes_at.tzinfo is None else payload.closes_at.astimezone(timezone.utc)
    provinces = sorted(set(payload.eligible_provinces))
    districts = sorted({code.strip() for code in payload.eligible_district_codes})
    cert_types = sorted(set(payload.accepted_certificate_types))
    if closes_at <= now:
        raise HTTPException(status_code=422, detail="Application closing date must be in the future.")
    if not set(provinces).issubset(PROVINCES) or not set(cert_types).issubset(CERTIFICATE_TYPES) or not cert_types:
        raise HTTPException(status_code=422, detail="Invalid province or certificate type scope.")
    if any(not code or len(code) > 40 for code in districts):
        raise HTTPException(status_code=422, detail="District codes must be non-empty official codes.")
    row = ScholarshipAnnouncement(
        scholarship_id=str(uuid.uuid4()), title=payload.title, description=payload.description,
        eligibility_summary=payload.eligibility_summary, closes_at=closes_at,
        eligible_provinces_json=json.dumps(provinces), eligible_district_codes_json=json.dumps(districts),
        accepted_certificate_types_json=json.dumps(cert_types), status="DRAFT", created_by=actor.actor_id,
    )
    db.add(row)
    audit(db, actor, "HEC_SCHOLARSHIP_CREATED", "SCHOLARSHIP", row.scholarship_id,
          {"eligible_provinces": provinces, "eligible_district_codes": districts, "accepted_certificate_types": cert_types})
    db.commit()
    return _announcement(row)


@router.post("/{scholarship_id}/publish")
def publish_scholarship(scholarship_id: str, actor: Actor = Depends(require("HEC_OFFICER")), db: Session = Depends(db_session)):
    row = db.get(ScholarshipAnnouncement, scholarship_id)
    if not row:
        raise HTTPException(status_code=404, detail="Scholarship announcement not found.")
    if row.status != "DRAFT" or _utc(row.closes_at) <= datetime.now(timezone.utc):
        raise HTTPException(status_code=409, detail="Only an open draft can be published.")
    row.status = "PUBLISHED"
    row.published_at = datetime.now(timezone.utc)
    audit(db, actor, "HEC_SCHOLARSHIP_PUBLISHED", "SCHOLARSHIP", row.scholarship_id)
    db.commit()
    return _announcement(row)


@router.get("")
def list_scholarships(actor: Actor = Depends(require("HEC_OFFICER", "STUDENT")), db: Session = Depends(db_session)):
    stmt = select(ScholarshipAnnouncement).order_by(ScholarshipAnnouncement.created_at.desc())
    if actor.role == "STUDENT":
        stmt = stmt.where(ScholarshipAnnouncement.status == "PUBLISHED",
                          ScholarshipAnnouncement.closes_at > datetime.now(timezone.utc))
    return [_announcement(row) for row in db.scalars(stmt.limit(250)).all()]


@router.post("/{scholarship_id}/applications", status_code=201)
def apply_for_scholarship(scholarship_id: str, payload: ScholarshipApply, actor: Actor = Depends(require("STUDENT")), db: Session = Depends(db_session)):
    if not actor.student_ref or not actor.student_ref.startswith("SYN-STU-"):
        raise HTTPException(status_code=403, detail="Student account must be bound to a synthetic student reference.")
    if not payload.consent:
        raise HTTPException(status_code=422, detail="Explicit consent to provincial certificate verification is required.")
    student = db.get(Student, actor.student_ref)
    if not student:
        raise HTTPException(status_code=404, detail="Student record not found.")
    scholarship = db.get(ScholarshipAnnouncement, scholarship_id)
    if not scholarship or scholarship.status != "PUBLISHED":
        raise HTTPException(status_code=404, detail="Published scholarship not found.")
    now = datetime.now(timezone.utc)
    closes_at = _utc(scholarship.closes_at)
    if closes_at <= now:
        raise HTTPException(status_code=409, detail="The scholarship application window has closed.")
    if db.scalar(select(ScholarshipApplication).where(
        ScholarshipApplication.scholarship_id == scholarship_id,
        ScholarshipApplication.student_ref == actor.student_ref
    )):
        raise HTTPException(status_code=409, detail="You have already applied for this scholarship.")
    accepted = _json_list(scholarship.accepted_certificate_types_json)
    if payload.certificate_type not in accepted:
        raise HTTPException(status_code=422, detail="This scholarship does not accept the selected certificate type.")
    if payload.issuing_province not in _json_list(scholarship.eligible_provinces_json) and _json_list(scholarship.eligible_provinces_json):
        raise HTTPException(status_code=422, detail="The issuing province is outside this scholarship's published scope.")
    verification = _verify_with_province(payload.issuing_province, payload, student.identity_subject_ref)
    if verification.get("verified") is not True or verification.get("status") != "VALID":
        raise HTTPException(status_code=422, detail="The provincial authority could not validate this Local/Domicile certificate.")
    verified_province = verification.get("province")
    district_code = verification.get("district_code")
    verified_type = verification.get("certificate_type")
    if verified_province != payload.issuing_province or verified_type != payload.certificate_type or not isinstance(district_code, str) or not district_code:
        raise HTTPException(status_code=422, detail="Provincial verification details do not match the submitted certificate.")
    allowed_districts = _json_list(scholarship.eligible_district_codes_json)
    eligible = not allowed_districts or district_code in allowed_districts
    reason = "Verified Local/Domicile certificate is within the published geographic scope." if eligible else "Verified certificate district is outside the published district quota."
    row = ScholarshipApplication(
        application_id=str(uuid.uuid4()), scholarship_id=scholarship_id, student_ref=actor.student_ref,
        certificate_type=verified_type,
        issuing_province=payload.issuing_province, verified_province=verified_province,
        verified_district_code=district_code, verification_status="VERIFIED",
        eligibility_status="ELIGIBLE" if eligible else "INELIGIBLE", eligibility_reason=reason,
        consent_reference=payload.consent_reference, provider_reference=verification.get("verification_reference"),
    )
    db.add(row)
    audit(db, actor, "HEC_SCHOLARSHIP_APPLICATION_SUBMITTED", "SCHOLARSHIP_APPLICATION", row.application_id,
          {"scholarship_id": scholarship_id, "verification_status": "VERIFIED",
           "eligibility_status": row.eligibility_status, "province": verified_province, "district_code": district_code})
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="You have already applied for this scholarship.") from exc
    return _application(row)


@router.get("/applications/mine")
def my_scholarship_applications(actor: Actor = Depends(require("STUDENT")), db: Session = Depends(db_session)):
    rows = db.scalars(select(ScholarshipApplication).where(
        ScholarshipApplication.student_ref == actor.student_ref
    ).order_by(ScholarshipApplication.created_at.desc())).all()
    return [_application(row) for row in rows]


@router.get("/{scholarship_id}/applications")
def scholarship_applications(scholarship_id: str, actor: Actor = Depends(require("HEC_OFFICER")), db: Session = Depends(db_session)):
    if not db.get(ScholarshipAnnouncement, scholarship_id):
        raise HTTPException(status_code=404, detail="Scholarship announcement not found.")
    rows = db.scalars(select(ScholarshipApplication).where(
        ScholarshipApplication.scholarship_id == scholarship_id
    ).order_by(ScholarshipApplication.created_at.desc()).limit(1000)).all()
    return [_application(row) for row in rows]



@router.get("/audit")
def scholarship_audit(actor: Actor = Depends(require("HEC_OFFICER")), db: Session = Depends(db_session)):
    actions = {"HEC_SCHOLARSHIP_CREATED", "HEC_SCHOLARSHIP_PUBLISHED",
               "HEC_SCHOLARSHIP_APPLICATION_SUBMITTED"}
    rows = db.scalars(select(AuditEvent).where(AuditEvent.action.in_(actions))
                      .order_by(AuditEvent.occurred_at.desc()).limit(500)).all()
    return [{
        "event_id": row.event_id, "actor_id": row.actor_id, "action": row.action,
        "resource_type": row.resource_type, "resource_id": row.resource_id,
        "details": json.loads(row.details), "occurred_at": row.occurred_at,
    } for row in rows]


# Shared discovery layer. Authorities publish announcements with their own role-bound
# credentials; this feed never accepts or processes applications on their behalf.
from datetime import datetime as _datetime
from pydantic import field_validator


class AdmissionsAnnouncement(Base):
    __tablename__ = "education_admissions_announcements"
    announcement_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    category: Mapped[str] = mapped_column(String(32), index=True)
    title: Mapped[str] = mapped_column(String(200))
    summary: Mapped[str] = mapped_column(Text)
    details: Mapped[str] = mapped_column(Text, default="")
    opens_at: Mapped[datetime | None] = mapped_column(nullable=True)
    closes_at: Mapped[datetime | None] = mapped_column(nullable=True, index=True)
    application_url: Mapped[str] = mapped_column(String(500), default="")
    source_url: Mapped[str] = mapped_column(String(500), default="")
    owner_role: Mapped[str] = mapped_column(String(48), index=True)
    owner_ref: Mapped[str] = mapped_column(String(100), index=True)
    status: Mapped[str] = mapped_column(String(16), default="PUBLISHED", index=True)
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))


class AdmissionsAnnouncementCreate(BaseModel):
    category: str = Field(pattern="^(HEC_SCHOLARSHIP|UNIVERSITY_ADMISSION|DIRECTORATE_ADMISSION|BISE_REGISTRATION|MDCAT|HEC_TEST)$")
    title: str = Field(min_length=4, max_length=200)
    summary: str = Field(min_length=10, max_length=2000)
    details: str = Field(default="", max_length=8000)
    opens_at: datetime | None = None
    closes_at: datetime | None = None
    application_url: str = Field(default="", max_length=500)
    source_url: str = Field(default="", max_length=500)

    @field_validator("application_url", "source_url")
    @classmethod
    def safe_portal_url(cls, value: str) -> str:
        if value and not (value.startswith("/") or value.startswith("https://")):
            raise ValueError("Links must be HTTPS URLs or local absolute paths.")
        return value


ANNOUNCEMENT_OWNERS = {
    "HEC_OFFICER": {"HEC_SCHOLARSHIP", "HEC_TEST"},
    "UNIVERSITY_REGISTRAR": {"UNIVERSITY_ADMISSION"},
    "BALOCHISTAN_DIRECTORATE": {"DIRECTORATE_ADMISSION"},
    "DIRECTORATE_OFFICER": {"DIRECTORATE_ADMISSION"},
    "BOARD_OFFICER": {"BISE_REGISTRATION"},
    "MDCAT_AUTHORITY": {"MDCAT"},
    "HEC_TEST_OFFICER": {"HEC_TEST"},
}


@router.get("/public-feed")
def public_admissions_feed(db: Session = Depends(db_session)):
    """Public, announcement-only feed; excludes drafts, applications and student records."""
    now = datetime.now(timezone.utc)
    items = []
    rows = db.scalars(select(AdmissionsAnnouncement).where(
        AdmissionsAnnouncement.status == "PUBLISHED"
    ).order_by(AdmissionsAnnouncement.created_at.desc()).limit(500)).all()
    for row in rows:
        closes = _utc(row.closes_at) if row.closes_at else None
        if closes and closes < now:
            continue
        items.append({
            "id": row.announcement_id, "category": row.category, "title": row.title,
            "summary": row.summary, "details": row.details, "opens_at": row.opens_at,
            "closes_at": row.closes_at, "application_url": row.application_url,
            "source_url": row.source_url, "owner": row.owner_ref,
            "published_at": row.created_at,
        })
    scholarships = db.scalars(select(ScholarshipAnnouncement).where(
        ScholarshipAnnouncement.status == "PUBLISHED",
        ScholarshipAnnouncement.closes_at > now
    ).order_by(ScholarshipAnnouncement.published_at.desc()).limit(250)).all()
    for row in scholarships:
        items.append({
            "id": row.scholarship_id, "category": "HEC_SCHOLARSHIP",
            "title": row.title, "summary": row.eligibility_summary or row.description,
            "details": row.description, "opens_at": row.published_at,
            "closes_at": row.closes_at, "application_url": "/scholarships/",
            "source_url": "https://www.hec.gov.pk/", "owner": "Higher Education Commission",
            "published_at": row.published_at or row.created_at,
        })
    items.sort(key=lambda item: str(item.get("published_at") or ""), reverse=True)
    return {"announcements": items, "count": len(items), "data_classification": "PUBLIC_ANNOUNCEMENTS_ONLY"}


@router.post("/announcements", status_code=201)
def publish_admissions_announcement(payload: AdmissionsAnnouncementCreate,
        actor: Actor = Depends(require(*ANNOUNCEMENT_OWNERS.keys())),
        db: Session = Depends(db_session)):
    allowed = ANNOUNCEMENT_OWNERS.get(actor.role, set())
    if payload.category not in allowed:
        raise HTTPException(status_code=403, detail="This authority account cannot publish this announcement category.")
    if payload.opens_at and payload.closes_at and _utc(payload.closes_at) <= _utc(payload.opens_at):
        raise HTTPException(status_code=422, detail="Closing time must be later than opening time.")
    row = AdmissionsAnnouncement(
        announcement_id=str(uuid.uuid4()), category=payload.category,
        title=payload.title, summary=payload.summary, details=payload.details,
        opens_at=payload.opens_at, closes_at=payload.closes_at,
        application_url=payload.application_url, source_url=payload.source_url,
        owner_role=actor.role, owner_ref=actor.actor_id, status="PUBLISHED",
    )
    db.add(row)
    audit(db, actor, "ADMISSIONS_ANNOUNCEMENT_PUBLISHED", "ADMISSIONS_ANNOUNCEMENT",
          row.announcement_id, {"category": row.category, "title": row.title})
    db.commit()
    return {"announcement_id": row.announcement_id, "status": row.status,
            "category": row.category, "owner_role": row.owner_role}
