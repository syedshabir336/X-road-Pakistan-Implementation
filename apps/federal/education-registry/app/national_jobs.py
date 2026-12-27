@router.get("/session")
def portal_session(actor: Actor = Depends(require("JOB_EMPLOYER", "STUDENT", "NATIONAL_ADMIN"))):
    return {"actor_id": actor.actor_id, "role": actor.role, "student_ref": actor.student_ref}


"""National Jobs Portal workflow for the synthetic Pakistan X-Road demonstrator.

Employer onboarding, vacancy publication, quota declarations and citizen applications.
IBCC/HEC verification is consent-gated and uses operator-configured X-Road endpoints only.
No live authority connection is configured by default.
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

router = APIRouter(prefix="/api/v1/national-jobs", tags=["national-jobs"])

EMPLOYER_TYPES = {"GOVERNMENT_DEPARTMENT", "MINISTRY", "AUTHORITY", "STATUTORY_BODY", "PRIVATE_COMPANY"}
QUOTA_TYPES = {"OPEN_MERIT", "PROVINCE", "DISTRICT", "LOCAL", "DOMICILE", "WOMEN", "MINORITY", "DISABILITY"}
PROVINCES = {"PUNJAB", "SINDH", "KHYBER_PAKHTUNKHWA", "BALOCHISTAN", "ISLAMABAD", "GILGIT_BALTISTAN", "AZAD_JAMMU_KASHMIR"}


def utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


class JobEmployer(Base):
    __tablename__ = "national_job_employers"
    employer_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    legal_name: Mapped[str] = mapped_column(String(200))
    employer_type: Mapped[str] = mapped_column(String(32), index=True)
    parent_ministry: Mapped[str] = mapped_column(String(200), default="")
    registration_reference: Mapped[str] = mapped_column(String(120), default="")
    official_domain: Mapped[str] = mapped_column(String(160), default="")
    status: Mapped[str] = mapped_column(String(20), default="PENDING", index=True)
    owner_actor_id: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    approved_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    decision_reason: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))


class JobPortalSetting(Base):
    __tablename__ = "national_job_portal_settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(String(20), default="false")
    updated_by: Mapped[str] = mapped_column(String(80))


class JobVacancy(Base):
    __tablename__ = "national_job_vacancies"
    job_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    employer_id: Mapped[str] = mapped_column(ForeignKey("national_job_employers.employer_id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    employment_type: Mapped[str] = mapped_column(String(32), default="REGULAR")
    pay_scale: Mapped[str] = mapped_column(String(40), default="")
    number_of_posts: Mapped[int]
    description: Mapped[str] = mapped_column(Text)
    minimum_qualification: Mapped[str] = mapped_column(String(300), default="")
    experience_requirement: Mapped[str] = mapped_column(String(300), default="")
    location_text: Mapped[str] = mapped_column(String(200), default="")
    location_province: Mapped[str] = mapped_column(String(40), default="")
    location_district_code: Mapped[str] = mapped_column(String(40), default="")
    quota_rules_json: Mapped[str] = mapped_column(Text, default="[]")
    closes_at: Mapped[datetime]
    status: Mapped[str] = mapped_column(String(16), default="DRAFT", index=True)
    created_by: Mapped[str] = mapped_column(String(80))
    published_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))


class JobApplication(Base):
    __tablename__ = "national_job_applications"
    __table_args__ = (UniqueConstraint("job_id", "student_ref", name="uq_national_job_student"),)
    application_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    job_id: Mapped[str] = mapped_column(ForeignKey("national_job_vacancies.job_id"), index=True)
    student_ref: Mapped[str] = mapped_column(ForeignKey("education_students.student_ref"), index=True)
    cover_letter: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(24), default="SUBMITTED", index=True)
    education_verification_status: Mapped[str] = mapped_column(String(24), default="NOT_REQUESTED")
    ibcc_result_json: Mapped[str] = mapped_column(Text, default="{}")
    hec_result_json: Mapped[str] = mapped_column(Text, default="{}")
    consent_reference: Mapped[str] = mapped_column(String(100), default="")
    consent_policy_version: Mapped[str] = mapped_column(String(40), default="")
    consented_at: Mapped[datetime | None] = mapped_column(nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))


class EmployerOnboarding(BaseModel):
    legal_name: str = Field(min_length=3, max_length=200)
    employer_type: str
    parent_ministry: str = Field(default="", max_length=200)
    registration_reference: str = Field(default="", max_length=120)
    official_domain: str = Field(default="", max_length=160)


class EmployerDecision(BaseModel):
    decision: str = Field(pattern="^(APPROVE|REJECT|SUSPEND)$")
    reason: str = Field(default="", max_length=500)


class PrivateEmployerSetting(BaseModel):
    enabled: bool


class QuotaRule(BaseModel):
    quota_type: str
    seats: int = Field(gt=0, le=100000)
    province: str | None = None
    district_code: str | None = Field(default=None, max_length=40)
    certificate_type: str | None = None
    notes: str = Field(default="", max_length=500)


class VacancyCreate(BaseModel):
    title: str = Field(min_length=4, max_length=200)
    employment_type: str = Field(default="REGULAR", pattern="^(REGULAR|CONTRACT|PROJECT|DAILY_WAGE|INTERNSHIP)$")
    pay_scale: str = Field(default="", max_length=40)
    number_of_posts: int = Field(gt=0, le=100000)
    description: str = Field(min_length=20, max_length=12000)
    minimum_qualification: str = Field(default="", max_length=300)
    experience_requirement: str = Field(default="", max_length=300)
    location_text: str = Field(default="", max_length=200)
    location_province: str = Field(default="", max_length=40)
    location_district_code: str = Field(default="", max_length=40)
    quota_rules: list[QuotaRule] = Field(default_factory=list, max_length=30)
    closes_at: datetime


class ApplyRequest(BaseModel):
    cover_letter: str = Field(default="", max_length=5000)


class EducationConsent(BaseModel):
    consent: bool
    consent_reference: str = Field(min_length=12, max_length=100)
    policy_version: str = Field(default="NJP-EDU-VERIFICATION-v1", min_length=5, max_length=40)
    credential_refs: list[str] = Field(default_factory=list, max_length=30)


def _json(value: str):
    try:
        return json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return {}


def _employer(row: JobEmployer):
    return {"employer_id": row.employer_id, "legal_name": row.legal_name, "employer_type": row.employer_type,
            "parent_ministry": row.parent_ministry, "registration_reference": row.registration_reference,
            "official_domain": row.official_domain, "status": row.status, "decision_reason": row.decision_reason}


def _quota(rule: QuotaRule) -> dict:
    return rule.model_dump()


def _vacancy(row: JobVacancy, employer: JobEmployer | None = None):
    return {"job_id": row.job_id, "employer_name": employer.legal_name if employer else None,
            "employer_type": employer.employer_type if employer else None, "title": row.title,
            "employment_type": row.employment_type, "pay_scale": row.pay_scale, "number_of_posts": row.number_of_posts,
            "description": row.description, "minimum_qualification": row.minimum_qualification,
            "experience_requirement": row.experience_requirement, "location_text": row.location_text,
            "location_province": row.location_province, "location_district_code": row.location_district_code,
            "quota_rules": _json(row.quota_rules_json), "closes_at": row.closes_at,
            "status": row.status, "published_at": row.published_at}


def _application(row: JobApplication):
    return {"application_id": row.application_id, "job_id": row.job_id, "status": row.status,
            "education_verification_status": row.education_verification_status,
            "ibcc": _json(row.ibcc_result_json), "hec": _json(row.hec_result_json),
            "created_at": row.created_at, "verified_at": row.verified_at}


def _owned_employer(db: Session, actor: Actor) -> JobEmployer:
    row = db.scalar(select(JobEmployer).where(JobEmployer.owner_actor_id == actor.actor_id))
    if not row or row.status != "APPROVED":
        raise HTTPException(status_code=403, detail="Employer account is not approved for publishing.")
    if row.employer_type == "PRIVATE_COMPANY" and not _private_employers_enabled(db):
        raise HTTPException(status_code=403, detail="Private-company posting is currently disabled by portal administration.")
    return row


def _private_employers_enabled(db: Session) -> bool:
    setting = db.get(JobPortalSetting, "PRIVATE_EMPLOYERS_ENABLED")
    return bool(setting and setting.value == "true")


def _validate_quota(rule: QuotaRule):
    if rule.quota_type not in QUOTA_TYPES:
        raise HTTPException(status_code=422, detail=f"Unsupported quota type: {rule.quota_type}")
    if rule.quota_type in {"PROVINCE", "DISTRICT", "LOCAL", "DOMICILE"}:
        if rule.province not in PROVINCES:
            raise HTTPException(status_code=422, detail="Geographic quota requires a valid province.")
    if rule.quota_type == "DISTRICT" and not rule.district_code:
        raise HTTPException(status_code=422, detail="District quota requires an official district code.")
    if rule.quota_type in {"LOCAL", "DOMICILE"} and rule.certificate_type != rule.quota_type:
        raise HTTPException(status_code=422, detail="Local and domicile quotas must explicitly name their certificate type.")


def _provider_call(authority: str, student: Student, credential_refs: list[str], consent_reference: str) -> dict:
    try:
        providers = json.loads(os.getenv("JOB_EDUCATION_XROAD_PROVIDERS", "{}"))
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=503, detail="Education X-Road provider configuration is invalid.") from exc
    provider = providers.get(authority) if isinstance(providers, dict) else None
    if not isinstance(provider, dict) or not provider.get("url") or not provider.get("client_id"):
        return {"verified": False, "status": "PROVIDER_NOT_CONFIGURED", "credentials": []}
    parsed = urllib.parse.urlparse(provider["url"])
    if parsed.scheme != "https" or not parsed.netloc:
        return {"verified": False, "status": "INVALID_PROVIDER_CONFIGURATION", "credentials": []}
    payload = json.dumps({"student_identity_ref": student.identity_subject_ref,
                          "credential_refs": credential_refs, "purpose": "NATIONAL_JOB_APPLICATION",
                          "consent_reference": consent_reference, "requesting_service": "NATIONAL_JOBS_PORTAL"}).encode()
    request = urllib.request.Request(provider["url"], data=payload, method="POST",
        headers={"Content-Type": "application/json", "X-Road-Client": provider["client_id"]})
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None
    try:
        opener = urllib.request.build_opener(NoRedirect)
        with opener.open(request, timeout=8) as response:
            result = json.loads(response.read(256000).decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return {"verified": False, "status": "PROVIDER_UNAVAILABLE", "credentials": []}
    if not isinstance(result, dict) or not isinstance(result.get("verified"), bool):
        return {"verified": False, "status": "INVALID_PROVIDER_RESPONSE", "credentials": []}
    credentials = []
    for item in result.get("credentials", [])[:50] if isinstance(result.get("credentials"), list) else []:
        if not isinstance(item, dict):
            continue
        credentials.append({key: str(item.get(key, ""))[:200] for key in
                            ("credential_ref", "qualification_level", "qualification_title", "awarding_body",
                             "issue_year", "result", "verification_reference")})
    return {"verified": result["verified"], "status": str(result.get("status", "VERIFIED" if result["verified"] else "NOT_VERIFIED"))[:40],
            "credentials": credentials}


@router.post("/employers/onboarding", status_code=201)
def apply_for_employer_account(payload: EmployerOnboarding, actor: Actor = Depends(require("JOB_EMPLOYER")), db: Session = Depends(db_session)):
    if payload.employer_type not in EMPLOYER_TYPES:
        raise HTTPException(status_code=422, detail="Unsupported employer type.")
    existing = db.scalar(select(JobEmployer).where(JobEmployer.owner_actor_id == actor.actor_id))
    if existing:
        return _employer(existing)
    if payload.employer_type == "PRIVATE_COMPANY" and not _private_employers_enabled(db):
        raise HTTPException(status_code=403, detail="Private-company posting is not currently enabled by portal administration.")
    row = JobEmployer(employer_id=str(uuid.uuid4()), legal_name=payload.legal_name,
        employer_type=payload.employer_type, parent_ministry=payload.parent_ministry,
        registration_reference=payload.registration_reference, official_domain=payload.official_domain,
        status="PENDING", owner_actor_id=actor.actor_id)
    db.add(row)
    audit(db, actor, "JOB_EMPLOYER_ONBOARDING_SUBMITTED", "JOB_EMPLOYER", row.employer_id,
          {"employer_type": row.employer_type})
    db.commit()
    return _employer(row)


@router.get("/employers/mine")
def my_employer_account(actor: Actor = Depends(require("JOB_EMPLOYER")), db: Session = Depends(db_session)):
    row = db.scalar(select(JobEmployer).where(JobEmployer.owner_actor_id == actor.actor_id))
    if not row:
        raise HTTPException(status_code=404, detail="No employer onboarding application found.")
    return _employer(row)


@router.get("/admin/employers")
def pending_employers(actor: Actor = Depends(require("NATIONAL_ADMIN")), db: Session = Depends(db_session)):
    rows = db.scalars(select(JobEmployer).order_by(JobEmployer.created_at.desc()).limit(500)).all()
    return [_employer(row) for row in rows]


@router.post("/admin/employers/{employer_id}/decision")
def decide_employer(employer_id: str, payload: EmployerDecision, actor: Actor = Depends(require("NATIONAL_ADMIN")), db: Session = Depends(db_session)):
    row = db.get(JobEmployer, employer_id)
    if not row:
        raise HTTPException(status_code=404, detail="Employer account not found.")
    if payload.decision == "APPROVE":
        if row.employer_type == "PRIVATE_COMPANY" and not _private_employers_enabled(db):
            raise HTTPException(status_code=403, detail="Enable private-company posting in portal settings before approving this employer.")
        row.status = "APPROVED"
    elif payload.decision == "REJECT":
        row.status = "REJECTED"
    else:
        row.status = "SUSPENDED"
    row.approved_by = actor.actor_id
    row.decision_reason = payload.reason
    audit(db, actor, f"JOB_EMPLOYER_{payload.decision}D", "JOB_EMPLOYER", row.employer_id,
          {"employer_type": row.employer_type, "reason": payload.reason})
    db.commit()
    return _employer(row)


@router.put("/admin/settings/private-employers")
def set_private_employers(payload: PrivateEmployerSetting, actor: Actor = Depends(require("NATIONAL_ADMIN")), db: Session = Depends(db_session)):
    row = db.get(JobPortalSetting, "PRIVATE_EMPLOYERS_ENABLED")
    if row is None:
        row = JobPortalSetting(key="PRIVATE_EMPLOYERS_ENABLED", value=str(payload.enabled).lower(), updated_by=actor.actor_id)
        db.add(row)
    else:
        row.value, row.updated_by = str(payload.enabled).lower(), actor.actor_id
    audit(db, actor, "JOB_PRIVATE_EMPLOYER_POSTING_SETTING_CHANGED", "JOB_PORTAL_SETTING",
          "PRIVATE_EMPLOYERS_ENABLED", {"enabled": payload.enabled})
    db.commit()
    return {"private_employers_enabled": payload.enabled}


@router.get("/employers/jobs")
def employer_vacancies(actor: Actor = Depends(require("JOB_EMPLOYER")), db: Session = Depends(db_session)):
    employer = _owned_employer(db, actor)
    rows = db.scalars(select(JobVacancy).where(JobVacancy.employer_id == employer.employer_id)
                      .order_by(JobVacancy.created_at.desc()).limit(500)).all()
    return [_vacancy(row, employer) for row in rows]


@router.post("/jobs", status_code=201)
def create_vacancy(payload: VacancyCreate, actor: Actor = Depends(require("JOB_EMPLOYER")), db: Session = Depends(db_session)):
    employer = _owned_employer(db, actor)
    closes_at = utc(payload.closes_at)
    if closes_at <= datetime.now(timezone.utc):
        raise HTTPException(status_code=422, detail="Closing date must be in the future.")
    if payload.location_province and payload.location_province not in PROVINCES:
        raise HTTPException(status_code=422, detail="Invalid job location province.")
    quotas = [_quota(rule) for rule in payload.quota_rules]
    for rule in payload.quota_rules:
        _validate_quota(rule)
    if sum(rule.seats for rule in payload.quota_rules) > payload.number_of_posts:
        raise HTTPException(status_code=422, detail="Quota seats cannot exceed the number of advertised posts.")
    row = JobVacancy(job_id=str(uuid.uuid4()), employer_id=employer.employer_id, title=payload.title,
        employment_type=payload.employment_type, pay_scale=payload.pay_scale, number_of_posts=payload.number_of_posts,
        description=payload.description, minimum_qualification=payload.minimum_qualification,
        experience_requirement=payload.experience_requirement, location_text=payload.location_text,
        location_province=payload.location_province, location_district_code=payload.location_district_code,
        quota_rules_json=json.dumps(quotas), closes_at=closes_at, created_by=actor.actor_id)
    db.add(row)
    audit(db, actor, "JOB_VACANCY_CREATED", "JOB_VACANCY", row.job_id,
          {"employer_id": employer.employer_id, "number_of_posts": row.number_of_posts, "quota_rules": quotas})
    db.commit()
    return _vacancy(row, employer)


@router.post("/jobs/{job_id}/publish")
def publish_vacancy(job_id: str, actor: Actor = Depends(require("JOB_EMPLOYER")), db: Session = Depends(db_session)):
    employer = _owned_employer(db, actor)
    row = db.get(JobVacancy, job_id)
    if not row or row.employer_id != employer.employer_id:
        raise HTTPException(status_code=404, detail="Vacancy not found.")
    if row.status != "DRAFT" or utc(row.closes_at) <= datetime.now(timezone.utc):
        raise HTTPException(status_code=409, detail="Only an open draft vacancy can be published.")
    row.status, row.published_at = "PUBLISHED", datetime.now(timezone.utc)
    audit(db, actor, "JOB_VACANCY_PUBLISHED", "JOB_VACANCY", row.job_id, {})
    db.commit()
    return _vacancy(row, employer)


@router.get("/jobs")
def list_vacancies(province: str | None = None, quota_type: str | None = None, db: Session = Depends(db_session)):
    now = datetime.now(timezone.utc)
    rows = db.scalars(select(JobVacancy).where(JobVacancy.status == "PUBLISHED").order_by(JobVacancy.published_at.desc()).limit(500)).all()
    result = []
    for row in rows:
        if utc(row.closes_at) <= now:
            continue
        employer = db.get(JobEmployer, row.employer_id)
        if not employer or employer.status != "APPROVED":
            continue
        if employer.employer_type == "PRIVATE_COMPANY" and not _private_employers_enabled(db):
            continue
        if province and row.location_province and row.location_province != province:
            continue
        if quota_type and not any(q.get("quota_type") == quota_type for q in _json(row.quota_rules_json)):
            continue
        result.append(_vacancy(row, employer))
    return result


@router.get("/jobs/{job_id}")
def get_vacancy(job_id: str, db: Session = Depends(db_session)):
    row = db.get(JobVacancy, job_id)
    if not row or row.status != "PUBLISHED" or utc(row.closes_at) <= datetime.now(timezone.utc):
        raise HTTPException(status_code=404, detail="Open published vacancy not found.")
    employer = db.get(JobEmployer, row.employer_id)
    if not employer or employer.status != "APPROVED" or (employer.employer_type == "PRIVATE_COMPANY" and not _private_employers_enabled(db)):
        raise HTTPException(status_code=404, detail="Open published vacancy not found.")
    return _vacancy(row, employer)


@router.post("/jobs/{job_id}/applications", status_code=201)
def apply_to_vacancy(job_id: str, payload: ApplyRequest, actor: Actor = Depends(require("STUDENT")), db: Session = Depends(db_session)):
    if not actor.student_ref:
        raise HTTPException(status_code=403, detail="Authenticated student identity is required.")
    student = db.get(Student, actor.student_ref)
    if not student:
        raise HTTPException(status_code=404, detail="Student education profile not found.")
    job = db.get(JobVacancy, job_id)
    if not job or job.status != "PUBLISHED" or utc(job.closes_at) <= datetime.now(timezone.utc):
        raise HTTPException(status_code=404, detail="Open published vacancy not found.")
    row = JobApplication(application_id=str(uuid.uuid4()), job_id=job_id, student_ref=student.student_ref,
                         cover_letter=payload.cover_letter)
    db.add(row)
    audit(db, actor, "NATIONAL_JOB_APPLICATION_SUBMITTED", "JOB_APPLICATION", row.application_id, {"job_id": job_id})
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="You have already applied for this vacancy.") from exc
    return _application(row)


@router.get("/applications/mine")
def my_applications(actor: Actor = Depends(require("STUDENT")), db: Session = Depends(db_session)):
    rows = db.scalars(select(JobApplication).where(JobApplication.student_ref == actor.student_ref)
                      .order_by(JobApplication.created_at.desc()).limit(500)).all()
    return [_application(row) for row in rows]


@router.post("/applications/{application_id}/verify-education")
def verify_education(application_id: str, payload: EducationConsent, actor: Actor = Depends(require("STUDENT")), db: Session = Depends(db_session)):
    if not payload.consent:
        raise HTTPException(status_code=422, detail="Explicit consent is required for IBCC and HEC verification.")
    row = db.get(JobApplication, application_id)
    if not row or row.student_ref != actor.student_ref:
        raise HTTPException(status_code=404, detail="Application not found.")
    student = db.get(Student, actor.student_ref)
    if not student:
        raise HTTPException(status_code=404, detail="Student education profile not found.")
    if row.education_verification_status == "VERIFIED":
        return _application(row)
    ibcc = _provider_call("IBCC", student, payload.credential_refs, payload.consent_reference)
    hec = _provider_call("HEC", student, payload.credential_refs, payload.consent_reference)
    row.ibcc_result_json, row.hec_result_json = json.dumps(ibcc), json.dumps(hec)
    row.consent_reference = payload.consent_reference
    row.consent_policy_version = payload.policy_version
    row.consented_at = datetime.now(timezone.utc)
    row.verified_at = datetime.now(timezone.utc)
    ibcc_ok = ibcc["verified"] or ibcc["status"] == "NOT_IN_REMIT"
    hec_ok = hec["verified"] or hec["status"] == "NOT_IN_REMIT"
    any_verified = ibcc["verified"] or hec["verified"]
    row.education_verification_status = "VERIFIED" if ibcc_ok and hec_ok and any_verified else (
        "PARTIALLY_VERIFIED" if any_verified else "UNVERIFIED")
    audit(db, actor, "NATIONAL_JOB_EDUCATION_VERIFICATION_REQUESTED", "JOB_APPLICATION", row.application_id,
          {"consent_reference": payload.consent_reference, "consent_policy_version": payload.policy_version, "ibcc_status": ibcc["status"], "hec_status": hec["status"]})
    db.commit()
    return _application(row)


@router.get("/jobs/{job_id}/applications")
def employer_applications(job_id: str, actor: Actor = Depends(require("JOB_EMPLOYER")), db: Session = Depends(db_session)):
    employer = _owned_employer(db, actor)
    job = db.get(JobVacancy, job_id)
    if not job or job.employer_id != employer.employer_id:
        raise HTTPException(status_code=404, detail="Vacancy not found.")
    rows = db.scalars(select(JobApplication).where(JobApplication.job_id == job_id)
                      .order_by(JobApplication.created_at.desc()).limit(1000)).all()
    return [{"application_id": row.application_id, "student_ref": row.student_ref, "status": row.status,
             "education_verification_status": row.education_verification_status,
             "ibcc": _json(row.ibcc_result_json), "hec": _json(row.hec_result_json),
             "created_at": row.created_at} for row in rows]
