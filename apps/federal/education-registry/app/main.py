"""Synthetic-only federated education records demonstrator.

Institutions remain authoritative for source records. Issuers verify their own records;
IBCC and HEC make separate attestation decisions within their respective remits.
No CNIC or real student data is accepted.
"""
from __future__ import annotations

import base64
import urllib.parse
import urllib.request
import hashlib
import hmac
import json
import os
import secrets
import uuid
import jwt
from pathlib import Path
from datetime import datetime, timezone
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from app.xroad_access import XRoadCallerContext, authorize_credential_verification, trusted_xroad_context
from pydantic import BaseModel, Field
from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

DATABASE_URL = os.getenv("EDUCATION_DATABASE_URL", "sqlite:///./education_synthetic.db")
OIDC_REQUIRED = os.getenv("OIDC_REQUIRED", "false").lower() == "true"
OIDC_ISSUER = os.getenv("OIDC_ISSUER", "http://localhost:8088/oidc")
OIDC_AUDIENCE = os.getenv("OIDC_API_AUDIENCE", "pakistan-xroad-apis")
OIDC_JWKS_URL = os.getenv("OIDC_JWKS_URL", "http://oidc-provider:8000/.well-known/jwks.json")
OIDC_JWKS = jwt.PyJWKClient(OIDC_JWKS_URL, cache_keys=True, lifespan=300)
OIDC_INTROSPECTION_REQUIRED = os.getenv("OIDC_INTROSPECTION_REQUIRED", "true").lower() == "true"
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
        return isinstance(result, dict) and result.get("active") is True
    except Exception:
        return False
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class Institution(Base):
    __tablename__ = "education_institutions"
    institution_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    institution_type: Mapped[str] = mapped_column(String(24), index=True)
    province: Mapped[str] = mapped_column(String(40), default="")
    recognition_status: Mapped[str] = mapped_column(String(24), default="PENDING")
    data_classification: Mapped[str] = mapped_column(String(16), default="SYNTHETIC")


class StaffAccount(Base):
    __tablename__ = "education_staff_accounts"
    staff_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    actor_id: Mapped[str] = mapped_column(String(80), index=True)
    role: Mapped[str] = mapped_column(String(40), index=True)
    institution_id: Mapped[str] = mapped_column(ForeignKey("education_institutions.institution_id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    active: Mapped[bool] = mapped_column(default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class InstitutionAdministrativeScope(Base):
    __tablename__ = "education_institution_scopes"
    institution_id: Mapped[str] = mapped_column(ForeignKey("education_institutions.institution_id"), primary_key=True)
    division: Mapped[str] = mapped_column(String(80), default="")
    district: Mapped[str] = mapped_column(String(80), index=True)
    tehsil: Mapped[str] = mapped_column(String(80), default="")


class Student(Base):
    __tablename__ = "education_students"
    student_ref: Mapped[str] = mapped_column(String(64), primary_key=True)
    identity_subject_ref: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(160))
    date_of_birth: Mapped[str] = mapped_column(String(10), default="")
    data_classification: Mapped[str] = mapped_column(String(16), default="SYNTHETIC")


class StudentInstitutionLink(Base):
    __tablename__ = "education_student_institution_links"
    student_ref: Mapped[str] = mapped_column(ForeignKey("education_students.student_ref"), primary_key=True)
    institution_id: Mapped[str] = mapped_column(ForeignKey("education_institutions.institution_id"), primary_key=True)
    relationship_type: Mapped[str] = mapped_column(String(24), default="ENROLLED_AT")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class InstitutionBoardAffiliation(Base):
    __tablename__ = "education_institution_board_affiliations"
    institution_id: Mapped[str] = mapped_column(ForeignKey("education_institutions.institution_id"), primary_key=True)
    board_institution_id: Mapped[str] = mapped_column(ForeignKey("education_institutions.institution_id"), primary_key=True)
    status: Mapped[str] = mapped_column(String(24), default="ACTIVE", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class UniversityCampus(Base):
    __tablename__ = "education_university_campuses"
    campus_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    institution_id: Mapped[str] = mapped_column(ForeignKey("education_institutions.institution_id"), index=True)
    campus_code: Mapped[str] = mapped_column(String(64), index=True)
    campus_name: Mapped[str] = mapped_column(String(160))
    city: Mapped[str] = mapped_column(String(80), default="")
    status: Mapped[str] = mapped_column(String(24), default="PENDING", index=True)
    submitted_by: Mapped[str] = mapped_column(String(80))
    decided_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)


class Enrollment(Base):
    __tablename__ = "education_enrollments"
    enrollment_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    student_ref: Mapped[str] = mapped_column(ForeignKey("education_students.student_ref"), index=True)
    institution_id: Mapped[str] = mapped_column(ForeignKey("education_institutions.institution_id"), index=True)
    campus_code: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    program: Mapped[str] = mapped_column(String(160))
    level: Mapped[str] = mapped_column(String(32), index=True)
    start_date: Mapped[str] = mapped_column(String(10))
    end_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class AcademicEvent(Base):
    __tablename__ = "education_academic_events"
    event_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    enrollment_id: Mapped[str] = mapped_column(ForeignKey("education_enrollments.enrollment_id"), index=True)
    event_type: Mapped[str] = mapped_column(String(32))
    academic_period: Mapped[str] = mapped_column(String(32))
    payload_json: Mapped[str] = mapped_column(Text, default="{}")
    recorded_by: Mapped[str] = mapped_column(String(80))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class Credential(Base):
    __tablename__ = "education_credentials"
    credential_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    student_ref: Mapped[str] = mapped_column(ForeignKey("education_students.student_ref"), index=True)
    enrollment_id: Mapped[str] = mapped_column(ForeignKey("education_enrollments.enrollment_id"), index=True)
    issuer_institution_id: Mapped[str] = mapped_column(ForeignKey("education_institutions.institution_id"), index=True)
    credential_type: Mapped[str] = mapped_column(String(32), index=True)
    credential_number: Mapped[str] = mapped_column(String(100), unique=True)
    title: Mapped[str] = mapped_column(String(200))
    award_date: Mapped[str] = mapped_column(String(10))
    result_summary: Mapped[str] = mapped_column(String(200), default="")
    source_hash: Mapped[str] = mapped_column(String(64))
    verification_status: Mapped[str] = mapped_column(String(24), default="PENDING", index=True)
    verified_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    data_classification: Mapped[str] = mapped_column(String(16), default="SYNTHETIC")


class UniversitySemester(Base):
    __tablename__ = "education_university_semesters"
    semester_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    enrollment_id: Mapped[str] = mapped_column(ForeignKey("education_enrollments.enrollment_id"), index=True)
    academic_period: Mapped[str] = mapped_column(String(32))
    credits_attempted: Mapped[float] = mapped_column(Float)
    credits_earned: Mapped[float] = mapped_column(Float)
    gpa: Mapped[float] = mapped_column(Float)
    standing: Mapped[str] = mapped_column(String(32), default="GOOD_STANDING")
    recorded_by: Mapped[str] = mapped_column(String(80))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class GraduationClearance(Base):
    __tablename__ = "education_graduation_clearances"
    clearance_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    enrollment_id: Mapped[str] = mapped_column(ForeignKey("education_enrollments.enrollment_id"), index=True)
    total_credits_earned: Mapped[float] = mapped_column(Float)
    cumulative_gpa: Mapped[float] = mapped_column(Float)
    minimum_credits: Mapped[float] = mapped_column(Float)
    minimum_gpa: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(24), index=True)
    assessed_by: Mapped[str] = mapped_column(String(80))
    assessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    assessment_reason: Mapped[str] = mapped_column(String(500))


class RecognizedProgram(Base):
    __tablename__ = "education_recognized_programs"
    recognition_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    institution_id: Mapped[str] = mapped_column(ForeignKey("education_institutions.institution_id"), index=True)
    campus_code: Mapped[str] = mapped_column(String(64), index=True)
    program_code: Mapped[str] = mapped_column(String(64), index=True)
    program_title: Mapped[str] = mapped_column(String(160))
    level: Mapped[str] = mapped_column(String(32), index=True)
    valid_from: Mapped[str] = mapped_column(String(10))
    valid_until: Mapped[str | None] = mapped_column(String(10), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="PENDING", index=True)
    submitted_by: Mapped[str] = mapped_column(String(80))
    decided_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)


class IBCCApplication(Base):
    __tablename__ = "education_ibcc_applications"
    application_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    student_ref: Mapped[str] = mapped_column(ForeignKey("education_students.student_ref"), index=True)
    credential_id: Mapped[str] = mapped_column(ForeignKey("education_credentials.credential_id"), index=True)
    requested_equivalence: Mapped[str] = mapped_column(String(80))
    purpose: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(24), default="PENDING", index=True)
    decision_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    decision_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class IBCCApplicationEvidence(Base):
    __tablename__ = "education_ibcc_application_evidence"
    application_id: Mapped[str] = mapped_column(ForeignKey("education_ibcc_applications.application_id"), primary_key=True)
    additional_subjects_json: Mapped[str] = mapped_column(Text, default="[]")
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class HECDeeniEquivalenceApplication(Base):
    """Synthetic HEC Deeni Asnad equivalence application and documentary evidence."""
    __tablename__ = "education_hec_deeni_equivalence_applications"
    application_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    student_ref: Mapped[str] = mapped_column(ForeignKey("education_students.student_ref"), index=True)
    credential_id: Mapped[str] = mapped_column(ForeignKey("education_credentials.credential_id"), index=True)
    sanad_type: Mapped[str] = mapped_column(String(32), index=True)
    mode_of_study: Mapped[str] = mapped_column(String(32), default="DARS_E_NIZAMI")
    evidence_json: Mapped[str] = mapped_column(Text, default="{}")
    status: Mapped[str] = mapped_column(String(24), default="PENDING", index=True)
    decision_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    decision_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class CredentialAuthorityCase(Base):
    """Separate IBCC/HEC attestation decisions; never overwrite issuer verification."""
    __tablename__ = "education_credential_authority_cases"
    case_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    credential_id: Mapped[str] = mapped_column(ForeignKey("education_credentials.credential_id"), index=True)
    student_ref: Mapped[str] = mapped_column(ForeignKey("education_students.student_ref"), index=True)
    authority: Mapped[str] = mapped_column(String(8), index=True)
    case_type: Mapped[str] = mapped_column(String(24), default="ATTESTATION")
    purpose: Mapped[str] = mapped_column(String(200), default="")
    status: Mapped[str] = mapped_column(String(24), default="PENDING", index=True)
    decision_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    decision_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class AuditEvent(Base):
    __tablename__ = "education_audit_events"
    event_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor_id: Mapped[str] = mapped_column(String(80), index=True)
    institution_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(64))
    resource_type: Mapped[str] = mapped_column(String(40))
    resource_id: Mapped[str] = mapped_column(String(64))
    details: Mapped[str] = mapped_column(Text, default="{}")
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class Actor:
    def __init__(self, actor_id: str, role: str, institution_id: str | None, student_ref: str | None = None, identity_subject_ref: str | None = None):
        self.actor_id, self.role, self.institution_id, self.student_ref = actor_id, role, institution_id, student_ref
        self.identity_subject_ref = identity_subject_ref


def db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def actor_from_header(authorization: str | None = Header(default=None), db: Session = Depends(db_session)) -> Actor:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Bearer authentication required")
    token = authorization[7:].strip()
    if OIDC_REQUIRED:
        try:
            key = OIDC_JWKS.get_signing_key_from_jwt(token).key
            claims = jwt.decode(token, key, algorithms=["RS256"], issuer=OIDC_ISSUER, audience=OIDC_AUDIENCE, options={"require": ["exp", "iat", "sub", "iss", "aud"]})
            if not oidc_session_is_active(token):
                raise ValueError("Inactive OIDC session")
        except Exception as exc:
            raise HTTPException(status_code=401, detail="OIDC access token validation failed") from exc
        allowed_roles = {"NATIONAL_ADMIN", "BALOCHISTAN_DIRECTORATE", "BALOCHISTAN_DEO", "SCHOOL_REGISTRAR", "MADRASA_REGISTRAR", "BOARD_OFFICER", "MADRASA_BOARD_OFFICER", "IBCC_OFFICER", "UNIVERSITY_REGISTRAR", "HEC_OFFICER", "STUDENT", "CITIZEN", "JOB_EMPLOYER"}
        roles = claims.get("roles", [])
        role = claims.get("education_role")
        if not isinstance(roles, list) or not role or role not in allowed_roles or role not in roles:
            raise HTTPException(status_code=403, detail="A valid education role claim is required")
        actor_id = claims.get("actor_id") or claims["sub"]
        institution_id = claims.get("institution_id")
        student_ref = claims.get("student_ref")
        identity_subject_ref = claims.get("identity_subject_ref")
        if not isinstance(actor_id, str) or not actor_id:
            raise HTTPException(status_code=403, detail="Education actor identity is missing")
        if role == "STUDENT" and (not isinstance(student_ref, str) or not student_ref.startswith("SYN-STU-")):
            raise HTTPException(status_code=403, detail="Student identity claim is invalid")
        if role == "CITIZEN" and (not isinstance(identity_subject_ref, str) or len(identity_subject_ref) < 8 or len(identity_subject_ref) > 128):
            raise HTTPException(status_code=403, detail="Citizen X-Road identity subject reference is missing or invalid")
        return Actor(actor_id, role, institution_id, student_ref, identity_subject_ref)
    try:
        configured = json.loads(os.getenv("EDUCATION_API_KEYS", "{}"))
    except json.JSONDecodeError:
        raise HTTPException(status_code=503, detail="EDUCATION_API_KEYS is invalid JSON")
    entry = configured.get(token)
    roles = {"NATIONAL_ADMIN", "BALOCHISTAN_DIRECTORATE", "BALOCHISTAN_DEO", "SCHOOL_REGISTRAR", "MADRASA_REGISTRAR", "BOARD_OFFICER", "MADRASA_BOARD_OFFICER", "IBCC_OFFICER", "UNIVERSITY_REGISTRAR", "HEC_OFFICER", "STUDENT", "CITIZEN", "JOB_EMPLOYER"}
    if isinstance(entry, dict) and entry.get("actor_id") and entry.get("role") in roles:
        identity_subject_ref = entry.get("identity_subject_ref")
        if entry.get("role") == "CITIZEN" and (not isinstance(identity_subject_ref, str) or len(identity_subject_ref) < 8 or len(identity_subject_ref) > 128):
            raise HTTPException(status_code=403, detail="Citizen X-Road identity subject reference is missing or invalid")
        return Actor(entry["actor_id"], entry["role"], entry.get("institution_id"), entry.get("student_ref"), identity_subject_ref)
    digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    account = db.scalar(select(StaffAccount).where(StaffAccount.token_hash == digest, StaffAccount.active.is_(True)))
    if account:
        institution = db.get(Institution, account.institution_id)
        if institution and institution.recognition_status == "RECOGNIZED" and institution.institution_type == "SCHOOL":
            return Actor(account.actor_id, account.role, account.institution_id)
    raise HTTPException(status_code=403, detail="Invalid, revoked, or unauthorized API key")


def require(*roles: str):
    def dependency(actor: Actor = Depends(actor_from_header)) -> Actor:
        if actor.role not in roles:
            raise HTTPException(status_code=403, detail="Insufficient education-registry role")
        return actor
    return dependency


def audit(db: Session, actor: Actor, action: str, resource_type: str, resource_id: str, details: dict[str, Any] | None = None):
    db.add(AuditEvent(actor_id=actor.actor_id, institution_id=actor.institution_id, action=action,
                      resource_type=resource_type, resource_id=resource_id,
                      details=json.dumps(details or {}, sort_keys=True)))


def owned_institution(db: Session, actor: Actor, allowed: set[str] | None = None) -> Institution:
    if not actor.institution_id:
        raise HTTPException(status_code=403, detail="API key must be bound to an institution")
    institution = db.get(Institution, actor.institution_id)
    if not institution or (allowed and institution.institution_type not in allowed):
        raise HTTPException(status_code=403, detail="Institution is not registered for this operation")
    if institution.recognition_status != "RECOGNIZED":
        raise HTTPException(status_code=403, detail="Institution is not recognized for registry operations")
    return institution


def ensure_synthetic(student_ref: str, identity_subject_ref: str):
    if not student_ref.startswith("SYN-STU-") or not identity_subject_ref.startswith("SYN-SUBJECT-"):
        raise HTTPException(status_code=422, detail="Only reserved synthetic student and identity references are accepted")


class InstitutionIn(BaseModel):
    institution_id: str = Field(min_length=3, max_length=64)
    name: str = Field(min_length=2, max_length=200)
    institution_type: str
    province: str = ""
    recognition_status: str = "PENDING"


class StaffAccountIn(BaseModel):
    actor_id: str = Field(min_length=3, max_length=80)
    institution_id: str = Field(min_length=3, max_length=64)


class InstitutionBoardAffiliationIn(BaseModel):
    institution_id: str = Field(min_length=3, max_length=64)
    board_institution_id: str = Field(min_length=3, max_length=64)


class InstitutionStudentLinkIn(BaseModel):
    student_ref: str = Field(min_length=8, max_length=64)
    institution_id: str = Field(min_length=3, max_length=64)


class InstitutionScopeIn(BaseModel):
    institution_id: str = Field(min_length=3, max_length=64)
    division: str = Field(default="", max_length=80)
    district: str = Field(min_length=2, max_length=80)
    tehsil: str = Field(default="", max_length=80)


class StudentIn(BaseModel):
    student_ref: str | None = None
    identity_subject_ref: str | None = None
    display_name: str = Field(min_length=1, max_length=160)
    date_of_birth: str = ""


class EnrollmentIn(BaseModel):
    student_ref: str
    campus_code: str | None = Field(default=None, min_length=2, max_length=64)
    program: str = Field(min_length=2, max_length=160)
    level: str
    start_date: str
    end_date: str | None = None


class AcademicEventIn(BaseModel):
    event_type: str
    academic_period: str
    payload: dict[str, Any] = Field(default_factory=dict)


class CredentialIn(BaseModel):
    enrollment_id: str
    credential_type: str
    credential_number: str
    title: str
    award_date: str
    result_summary: str = ""
    source_hash: str = Field(min_length=64, max_length=64)


class VerificationIn(BaseModel):
    decision: str
    reason: str = Field(min_length=5, max_length=500)

class CredentialRevocationIn(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


class UniversitySemesterIn(BaseModel):
    academic_period: str = Field(min_length=3, max_length=32)
    credits_attempted: float = Field(gt=0, le=40)
    credits_earned: float = Field(ge=0, le=40)
    gpa: float = Field(ge=0, le=4)
    standing: str = Field(default="GOOD_STANDING", max_length=32)


class GraduationAssessmentIn(BaseModel):
    minimum_credits: float = Field(default=120, gt=0, le=300)
    minimum_gpa: float = Field(default=2.0, ge=0, le=4)


class CampusIn(BaseModel):
    campus_code: str = Field(min_length=2, max_length=64)
    campus_name: str = Field(min_length=2, max_length=160)
    city: str = Field(default="", max_length=80)


class CampusDecisionIn(BaseModel):
    decision: str
    reason: str = Field(min_length=5, max_length=500)


class ProgramRecognitionIn(BaseModel):
    campus_code: str = Field(min_length=2, max_length=64)
    program_code: str = Field(min_length=2, max_length=64)
    program_title: str = Field(min_length=2, max_length=160)
    level: str
    valid_from: str = Field(min_length=10, max_length=10)
    valid_until: str | None = Field(default=None, min_length=10, max_length=10)


class ProgramRecognitionDecisionIn(BaseModel):
    decision: str
    reason: str = Field(min_length=5, max_length=500)

class RecognitionStatusIn(BaseModel):
    action: str
    reason: str = Field(min_length=5, max_length=500)


class IBCCApplicationIn(BaseModel):
    credential_id: str
    requested_equivalence: str = Field(min_length=2, max_length=80)
    purpose: str = Field(default="", max_length=200)
    additional_subjects_passed: list[str] = Field(default_factory=list, max_length=10)


class IBCCDecisionIn(BaseModel):
    decision: str
    reason: str = Field(min_length=5, max_length=500)


class AuthorityCaseIn(BaseModel):
    credential_id: str
    purpose: str = Field(default="", max_length=200)


class AuthorityCaseDecisionIn(BaseModel):
    decision: str
    reason: str = Field(min_length=5, max_length=500)


class HECDeeniStudyPeriodIn(BaseModel):
    sanad: str
    start_date: str = Field(min_length=10, max_length=10)
    end_date: str = Field(min_length=10, max_length=10)


class HECDeeniEquivalenceIn(BaseModel):
    credential_id: str
    mode_of_study: str = "DARS_E_NIZAMI"
    e02_verified_by_nazim: bool = False
    identity_details_match: bool = False
    sanad_copies_verified: bool = False
    kashful_darajat_verified: bool = False
    yearwise_kashful_darajat_verified: bool = False
    gazette_notification_verified: bool = False
    originals_submitted_by_courier: bool = False
    ibcc_aama_application_id: str | None = None
    ibcc_khasa_application_id: str | None = None
    ibcc_aama_attestation_case_id: str | None = None
    ibcc_khasa_attestation_case_id: str | None = None
    bachelor_english_passed: bool = False
    bachelor_pakistan_studies_passed: bool = False
    formal_matric_verified: bool = False
    formal_intermediate_verified: bool = False
    formal_bachelor_verified: bool = False
    sanad_periods: list[HECDeeniStudyPeriodIn] = Field(default_factory=list, max_length=4)


app = FastAPI(title="Pakistan National Education Records — Synthetic Demonstrator", version="0.1.0")


@app.middleware("http")
async def bind_authenticated_xroad_ingress(request: Request, call_next):
    """Bind X-Road metadata only when the private mTLS ingress proves its hop token."""
    expected_token = os.getenv("EDUCATION_XROAD_INGRESS_TOKEN", "")
    supplied_token = request.headers.get("X-Trusted-Ingress-Token", "")
    if len(expected_token) >= 32 and supplied_token and hmac.compare_digest(supplied_token, expected_token):
        client_id = request.headers.get("X-Road-Client", "").strip()
        service_id = request.headers.get("X-Road-Service", "").strip()
        if client_id and service_id:
            request.state.xroad_context = XRoadCallerContext(
                client_id=client_id,
                service_id=service_id,
                ingress_verified=True,
                correlation_id=request.headers.get("X-Road-Id", "").strip() or str(uuid.uuid4()),
            )
    response = await call_next(request)
    return response


@app.on_event("startup")
def startup():
    # Demo only; production must use reviewed Alembic migrations.
    Base.metadata.create_all(bind=engine)
    # Backfill school/madrasa links for pre-existing synthetic students with owned enrolments.
    with SessionLocal() as db:
        linked_rows = db.execute(select(Enrollment.student_ref, Enrollment.institution_id).join(
            Institution, Institution.institution_id == Enrollment.institution_id
        ).where(Institution.institution_type.in_({"SCHOOL", "MADRASA"})).distinct()).all()
        for student_ref, institution_id in linked_rows:
            if not db.get(StudentInstitutionLink, (student_ref, institution_id)):
                db.add(StudentInstitutionLink(student_ref=student_ref, institution_id=institution_id))
        db.commit()


@app.get("/health")
def health():
    return {"status": "ok", "data_classification": "SYNTHETIC"}


@app.get("/xroad/openapi.json", include_in_schema=False)
def xroad_openapi():
    """Minimal X-Road REST service description; publish only public credential verification."""
    service_url = os.getenv("EDUCATION_XROAD_SERVICE_URL", "https://education-xroad-ingress:8443").rstrip("/")
    return {
        "openapi": "3.0.3",
        "info": {"title": "Pakistan Synthetic Education Credential Verification", "version": "1.0.0", "description": "X-Road provider contract for public verification of synthetic education credentials only."},
        "servers": [{"url": service_url}],
        "paths": {
            "/api/v1/education/credentials/{credential_id}/public-verification": {
                "get": {
                    "operationId": "getPublicEducationCredentialVerification",
                    "summary": "Verify a synthetic education credential",
                    "description": "Returns synthetic credential status only. Provider authorization requires a trusted authenticated ingress context; caller-supplied X-Road-Client headers are not trusted.",
                    "parameters": [{"name": "credential_id", "in": "path", "required": True, "schema": {"type": "string", "maxLength": 36}}, {"name": "X-Road-Client", "in": "header", "required": True, "description": "X-Road protocol metadata forwarded by the mutually authenticated Security Server ingress; not trusted on a direct connection.", "schema": {"type": "string", "maxLength": 255}}, {"name": "X-Road-Service", "in": "header", "required": True, "description": "X-Road service identifier forwarded by the authenticated Security Server ingress.", "schema": {"type": "string", "maxLength": 255}}, {"name": "X-Road-Purpose", "in": "header", "required": True, "schema": {"type": "string", "minLength": 1, "maxLength": 200}}],
                    "responses": {
                        "200": {"description": "Public credential verification result", "content": {"application/json": {"schema": {"type": "object", "required": ["credential_id", "credential_type", "title", "issuer", "award_date", "verification_status", "data_classification"], "properties": {"credential_id": {"type": "string"}, "credential_type": {"type": "string"}, "title": {"type": "string"}, "issuer": {"type": "string"}, "award_date": {"type": "string", "format": "date"}, "verification_status": {"type": "string"}, "data_classification": {"type": "string", "enum": ["SYNTHETIC"]}}}}}},
                        "403": {"description": "Consumer, purpose, or record scope is not authorised"},
                        "404": {"description": "Synthetic credential not found"},
                        "503": {"description": "Trusted X-Road ingress context is not configured"}
                    }
                }
            }
        }
    }



@app.get("/api/v1/education/hec/institutions")
def hec_list_institutions(actor: Actor = Depends(require("HEC_OFFICER")), db: Session = Depends(db_session)):
    rows = db.scalars(select(Institution).where(Institution.institution_type == "UNIVERSITY").order_by(Institution.name)).all()
    return [{"institution_id": r.institution_id, "name": r.name, "province": r.province,
             "recognition_status": r.recognition_status, "data_classification": "SYNTHETIC"} for r in rows]


@app.get("/api/v1/education/hec/credentials")
def hec_list_credentials(actor: Actor = Depends(require("HEC_OFFICER")), db: Session = Depends(db_session)):
    rows = db.execute(select(Credential, Institution).join(Institution, Credential.issuer_institution_id == Institution.institution_id)
                      .where(Institution.institution_type == "UNIVERSITY").order_by(Credential.award_date.desc()).limit(500)).all()
    return [{"credential_id": credential.credential_id, "credential_type": credential.credential_type,
             "credential_number": credential.credential_number, "title": credential.title,
             "award_date": credential.award_date, "verification_status": credential.verification_status,
             "issuer_institution_id": issuer.institution_id, "issuer": issuer.name,
             "data_classification": "SYNTHETIC"} for credential, issuer in rows]


@app.get("/api/v1/education/hec/audit")
def hec_audit_log(actor: Actor = Depends(require("HEC_OFFICER")), db: Session = Depends(db_session)):
    actions = {"INSTITUTION_SUSPENDED", "INSTITUTION_REINSTATED", "UNIVERSITY_CAMPUS_SUBMITTED",
               "UNIVERSITY_CAMPUS_DECIDED", "UNIVERSITY_CAMPUS_SUSPENDED", "UNIVERSITY_CAMPUS_REINSTATED",
               "PROGRAM_RECOGNITION_SUBMITTED", "PROGRAM_RECOGNITION_DECIDED",
               "PROGRAM_RECOGNITION_SUSPENDED", "PROGRAM_RECOGNITION_REINSTATED"}
    rows = db.scalars(select(AuditEvent).where(AuditEvent.action.in_(actions))
                      .order_by(AuditEvent.occurred_at.desc()).limit(300)).all()
    return [{"event_id": e.event_id, "actor_id": e.actor_id, "action": e.action,
             "resource_type": e.resource_type, "resource_id": e.resource_id,
             "occurred_at": e.occurred_at, "details": json.loads(e.details)} for e in rows]

@app.post("/api/v1/education/institutions", status_code=201)
def register_institution(payload: InstitutionIn, actor: Actor = Depends(require("NATIONAL_ADMIN")), db: Session = Depends(db_session)):
    if payload.institution_type not in {"SCHOOL", "PRIVATE_SCHOOL", "MADRASA", "DISTRICT_EDUCATION_OFFICE", "BISE", "FBISE", "BBTE", "WIFAQ_UL_MADARIS", "IBCC", "UNIVERSITY", "HEC"}:
        raise HTTPException(status_code=422, detail="Unsupported institution type")
    if payload.recognition_status not in {"PENDING", "RECOGNIZED", "SUSPENDED"}:
        raise HTTPException(status_code=422, detail="Invalid recognition status")
    if db.get(Institution, payload.institution_id):
        raise HTTPException(status_code=409, detail="Institution already exists")
    row = Institution(**payload.model_dump(), data_classification="SYNTHETIC")
    db.add(row)
    audit(db, actor, "INSTITUTION_REGISTERED", "institution", row.institution_id)
    db.commit()
    return {"institution_id": row.institution_id, "recognition_status": row.recognition_status, "data_classification": "SYNTHETIC"}


@app.post("/api/v1/education/institution-affiliations", status_code=201)
def create_institution_board_affiliation(payload: InstitutionBoardAffiliationIn,
        actor: Actor = Depends(require("NATIONAL_ADMIN")), db: Session = Depends(db_session)):
    """National registry records a synthetic school-to-FBISE or madrasa-to-Wifaq affiliation."""
    source = db.get(Institution, payload.institution_id)
    board = db.get(Institution, payload.board_institution_id)
    if not source or not board:
        raise HTTPException(status_code=404, detail="Source institution or examination board not found")
    valid_pair = ((source.institution_type == "SCHOOL" and board.institution_type == "FBISE") or
                  (source.institution_type == "MADRASA" and board.institution_type == "WIFAQ_UL_MADARIS"))
    if not valid_pair:
        raise HTTPException(status_code=422, detail="Only school-to-FBISE and madrasa-to-Wifaq affiliations are supported")
    if source.recognition_status != "RECOGNIZED" or board.recognition_status != "RECOGNIZED":
        raise HTTPException(status_code=409, detail="Both source institution and board must be recognized")
    row = db.get(InstitutionBoardAffiliation, (source.institution_id, board.institution_id))
    if row and row.status == "ACTIVE":
        raise HTTPException(status_code=409, detail="Institution is already actively affiliated with this board")
    if row is None:
        row = InstitutionBoardAffiliation(institution_id=source.institution_id,
            board_institution_id=board.institution_id, status="ACTIVE")
        db.add(row)
    else:
        row.status = "ACTIVE"
    audit(db, actor, "INSTITUTION_BOARD_AFFILIATED", "institution_board_affiliation",
          f"{source.institution_id}:{board.institution_id}")
    db.commit()
    return {"institution_id": source.institution_id, "board_institution_id": board.institution_id,
            "status": row.status, "data_classification": "SYNTHETIC"}


@app.post("/api/v1/education/institution-student-links", status_code=201)
def link_existing_student_to_institution(payload: InstitutionStudentLinkIn,
        actor: Actor = Depends(require("NATIONAL_ADMIN")), db: Session = Depends(db_session)):
    """National registry records a synthetic school/madrasa association after transfer/source checks."""
    student = db.get(Student, payload.student_ref)
    institution = db.get(Institution, payload.institution_id)
    if not student or not institution or institution.institution_type not in {"SCHOOL", "MADRASA"}:
        raise HTTPException(status_code=404, detail="Student or eligible school/madrasa institution not found")
    existing = db.get(StudentInstitutionLink, (student.student_ref, institution.institution_id))
    if existing:
        raise HTTPException(status_code=409, detail="Student is already linked to this institution")
    db.add(StudentInstitutionLink(student_ref=student.student_ref, institution_id=institution.institution_id))
    audit(db, actor, "STUDENT_INSTITUTION_LINKED", "student", student.student_ref,
          {"institution_id": institution.institution_id})
    db.commit()
    return {"student_ref": student.student_ref, "institution_id": institution.institution_id,
            "status": "LINKED", "data_classification": "SYNTHETIC"}


@app.get("/api/v1/education/institution-affiliations")
def list_own_board_affiliations(actor: Actor = Depends(require("SCHOOL_REGISTRAR", "MADRASA_REGISTRAR")),
        db: Session = Depends(db_session)):
    source_type = "SCHOOL" if actor.role == "SCHOOL_REGISTRAR" else "MADRASA"
    source = owned_institution(db, actor, {source_type})
    rows = db.execute(select(InstitutionBoardAffiliation, Institution).join(
        Institution, Institution.institution_id == InstitutionBoardAffiliation.board_institution_id
    ).where(InstitutionBoardAffiliation.institution_id == source.institution_id,
            InstitutionBoardAffiliation.status == "ACTIVE")).all()
    return [{"board_institution_id": board.institution_id, "board_name": board.name,
             "board_type": board.institution_type, "status": affiliation.status}
            for affiliation, board in rows]


@app.post("/api/v1/education/institution-scopes", status_code=200)
def assign_institution_scope(payload: InstitutionScopeIn, actor: Actor = Depends(require("NATIONAL_ADMIN")), db: Session = Depends(db_session)):
    """Assign synthetic province/division/district metadata; only national registry administration can provision scopes."""
    institution = db.get(Institution, payload.institution_id)
    if not institution or institution.institution_type not in {"SCHOOL", "DISTRICT_EDUCATION_OFFICE"}:
        raise HTTPException(status_code=404, detail="School or district education office not found")
    if institution.province.casefold() != "balochistan":
        raise HTTPException(status_code=422, detail="This initial administrative-scope model is limited to Balochistan")
    row = db.get(InstitutionAdministrativeScope, institution.institution_id)
    if row is None:
        row = InstitutionAdministrativeScope(institution_id=institution.institution_id,
            division=payload.division, district=payload.district, tehsil=payload.tehsil)
        db.add(row)
    else:
        row.division, row.district, row.tehsil = payload.division, payload.district, payload.tehsil
    audit(db, actor, "INSTITUTION_ADMINISTRATIVE_SCOPE_ASSIGNED", "institution", institution.institution_id,
          {"division": row.division, "district": row.district, "tehsil": row.tehsil})
    db.commit()
    return {"institution_id": row.institution_id, "division": row.division, "district": row.district, "tehsil": row.tehsil}


def _balochistan_deo_district(db: Session, actor: Actor) -> str:
    office = owned_institution(db, actor, {"DISTRICT_EDUCATION_OFFICE"})
    if office.province.casefold() != "balochistan":
        raise HTTPException(status_code=403, detail="DEO account is outside Balochistan")
    scope = db.get(InstitutionAdministrativeScope, office.institution_id)
    if not scope or not scope.district:
        raise HTTPException(status_code=403, detail="DEO office has no assigned district scope")
    return scope.district


@app.get("/api/v1/education/deo/balochistan/schools")
def list_deo_schools(actor: Actor = Depends(require("BALOCHISTAN_DEO")), db: Session = Depends(db_session)):
    """District education office sees only government schools assigned to its district."""
    district = _balochistan_deo_district(db, actor)
    rows = db.execute(select(Institution, InstitutionAdministrativeScope).join(
        InstitutionAdministrativeScope, InstitutionAdministrativeScope.institution_id == Institution.institution_id
    ).where(Institution.institution_type == "SCHOOL",
            Institution.province.ilike("balochistan"),
            InstitutionAdministrativeScope.district == district)
     .order_by(Institution.name).limit(1000)).all()
    return [{"institution_id": school.institution_id, "name": school.name, "district": scope.district,
             "division": scope.division, "tehsil": scope.tehsil, "recognition_status": school.recognition_status}
            for school, scope in rows]


@app.post("/api/v1/education/institutions/{institution_id}/status")
def update_institution_status(institution_id: str, payload: RecognitionStatusIn,
                               actor: Actor = Depends(require("HEC_OFFICER")), db: Session = Depends(db_session)):
    institution = db.get(Institution, institution_id)
    if not institution or institution.institution_type != "UNIVERSITY":
        raise HTTPException(status_code=404, detail="HEC-governed university institution not found")
    transitions = {"SUSPEND": ("RECOGNIZED", "SUSPENDED"), "REINSTATE": ("SUSPENDED", "RECOGNIZED")}
    if payload.action not in transitions:
        raise HTTPException(status_code=422, detail="Action must be SUSPEND or REINSTATE")
    expected, target = transitions[payload.action]
    if institution.recognition_status != expected:
        raise HTTPException(status_code=409, detail=f"Institution must be {expected} before this action")
    institution.recognition_status = target
    audit(db, actor, "INSTITUTION_SUSPENDED" if payload.action == "SUSPEND" else "INSTITUTION_REINSTATED",
          "institution", institution.institution_id,
          {"from_status": expected, "to_status": target, "reason": payload.reason})
    db.commit()
    return {"institution_id": institution.institution_id, "recognition_status": institution.recognition_status}


@app.post("/api/v1/education/campuses", status_code=201)
def submit_university_campus(payload: CampusIn, actor: Actor = Depends(require("UNIVERSITY_REGISTRAR")),
                             db: Session = Depends(db_session)):
    institution = owned_institution(db, actor, {"UNIVERSITY"})
    existing = db.scalar(select(UniversityCampus).where(
        UniversityCampus.institution_id == institution.institution_id,
        UniversityCampus.campus_code == payload.campus_code))
    if existing:
        raise HTTPException(status_code=409, detail="Campus code already exists for this university")
    row = UniversityCampus(campus_id=str(uuid.uuid4()), institution_id=institution.institution_id,
                           **payload.model_dump(), status="PENDING", submitted_by=actor.actor_id)
    db.add(row)
    audit(db, actor, "UNIVERSITY_CAMPUS_SUBMITTED", "university_campus", row.campus_id,
          {"campus_code": row.campus_code})
    db.commit()
    return {"campus_id": row.campus_id, "campus_code": row.campus_code, "status": row.status}


@app.get("/api/v1/education/campuses")
def list_university_campuses(actor: Actor = Depends(require("UNIVERSITY_REGISTRAR", "HEC_OFFICER")),
                             db: Session = Depends(db_session)):
    query = select(UniversityCampus)
    if actor.role == "UNIVERSITY_REGISTRAR":
        institution = owned_institution(db, actor, {"UNIVERSITY"})
        query = query.where(UniversityCampus.institution_id == institution.institution_id)
    rows = db.scalars(query.order_by(UniversityCampus.campus_code)).all()
    return [{"campus_id": r.campus_id, "institution_id": r.institution_id, "campus_code": r.campus_code,
             "campus_name": r.campus_name, "city": r.city, "status": r.status,
             "decision_reason": r.decision_reason} for r in rows]


@app.post("/api/v1/education/campuses/{campus_id}/decision")
def decide_university_campus(campus_id: str, payload: CampusDecisionIn,
                             actor: Actor = Depends(require("HEC_OFFICER")), db: Session = Depends(db_session)):
    row = db.get(UniversityCampus, campus_id)
    if not row:
        raise HTTPException(status_code=404, detail="Campus submission not found")
    if row.status != "PENDING":
        raise HTTPException(status_code=409, detail="Only pending campus submissions can be decided")
    if payload.decision not in {"APPROVED", "REJECTED"}:
        raise HTTPException(status_code=422, detail="Decision must be APPROVED or REJECTED")
    row.status, row.decided_by = payload.decision, actor.actor_id
    row.decided_at, row.decision_reason = datetime.now(timezone.utc), payload.reason
    audit(db, actor, "UNIVERSITY_CAMPUS_DECIDED", "university_campus", row.campus_id,
          {"decision": payload.decision})
    db.commit()
    return {"campus_id": row.campus_id, "status": row.status, "decided_at": row.decided_at}


@app.post("/api/v1/education/campuses/{campus_id}/status")
def update_campus_status(campus_id: str, payload: RecognitionStatusIn,
                         actor: Actor = Depends(require("HEC_OFFICER")), db: Session = Depends(db_session)):
    row = db.get(UniversityCampus, campus_id)
    if not row:
        raise HTTPException(status_code=404, detail="Campus not found")
    transitions = {"SUSPEND": ("APPROVED", "SUSPENDED"), "REINSTATE": ("SUSPENDED", "APPROVED")}
    if payload.action not in transitions:
        raise HTTPException(status_code=422, detail="Action must be SUSPEND or REINSTATE")
    expected, target = transitions[payload.action]
    if row.status != expected:
        raise HTTPException(status_code=409, detail=f"Campus must be {expected} before this action")
    row.status = target
    row.decided_by = actor.actor_id
    row.decided_at = datetime.now(timezone.utc)
    row.decision_reason = payload.reason
    audit(db, actor, "UNIVERSITY_CAMPUS_SUSPENDED" if payload.action == "SUSPEND" else "UNIVERSITY_CAMPUS_REINSTATED", "university_campus", row.campus_id,
          {"from_status": expected, "to_status": target, "reason": payload.reason})
    db.commit()
    return {"campus_id": row.campus_id, "status": row.status, "decided_at": row.decided_at}


@app.post("/api/v1/education/program-recognitions", status_code=201)
def submit_program_recognition(payload: ProgramRecognitionIn,
                               actor: Actor = Depends(require("UNIVERSITY_REGISTRAR")),
                               db: Session = Depends(db_session)):
    institution = owned_institution(db, actor, {"UNIVERSITY"})
    if payload.level not in {"UNDERGRADUATE", "POSTGRADUATE", "DOCTORAL"}:
        raise HTTPException(status_code=422, detail="Unsupported university program level")
    campus = db.scalar(select(UniversityCampus).where(
        UniversityCampus.institution_id == institution.institution_id,
        UniversityCampus.campus_code == payload.campus_code,
        UniversityCampus.status == "APPROVED"))
    if not campus:
        raise HTTPException(status_code=409, detail="Program recognition requires an HEC-approved campus")
    try:
        start = datetime.strptime(payload.valid_from, "%Y-%m-%d").date()
        end = datetime.strptime(payload.valid_until, "%Y-%m-%d").date() if payload.valid_until else None
    except ValueError:
        raise HTTPException(status_code=422, detail="Recognition dates must use YYYY-MM-DD")
    if end and end < start:
        raise HTTPException(status_code=422, detail="Recognition validity end precedes its start")
    today = datetime.now(timezone.utc).date()
    duplicate_candidates = db.scalars(select(RecognizedProgram).where(
        RecognizedProgram.institution_id == institution.institution_id,
        RecognizedProgram.campus_code == payload.campus_code,
        RecognizedProgram.program_code == payload.program_code,
        RecognizedProgram.status.in_({"PENDING", "APPROVED"}))).all()
    duplicate = next((candidate for candidate in duplicate_candidates
                      if candidate.status == "PENDING" or
                      candidate.valid_until is None or
                      datetime.strptime(candidate.valid_until, "%Y-%m-%d").date() >= today), None)
    if duplicate:
        raise HTTPException(status_code=409, detail="A pending or approved record already exists for this campus and program")
    row = RecognizedProgram(recognition_id=str(uuid.uuid4()), institution_id=institution.institution_id,
                            **payload.model_dump(), status="PENDING", submitted_by=actor.actor_id)
    db.add(row)
    audit(db, actor, "PROGRAM_RECOGNITION_SUBMITTED", "recognized_program", row.recognition_id,
          {"campus_code": row.campus_code, "program_code": row.program_code})
    db.commit()
    return {"recognition_id": row.recognition_id, "status": row.status}


@app.get("/api/v1/education/program-recognitions")
def list_program_recognitions(actor: Actor = Depends(require("UNIVERSITY_REGISTRAR", "HEC_OFFICER")),
                              db: Session = Depends(db_session)):
    query = select(RecognizedProgram)
    if actor.role == "UNIVERSITY_REGISTRAR":
        institution = owned_institution(db, actor, {"UNIVERSITY"})
        query = query.where(RecognizedProgram.institution_id == institution.institution_id)
    rows = db.scalars(query.order_by(RecognizedProgram.program_code)).all()
    today = datetime.now(timezone.utc).date()
    return [{"recognition_id": r.recognition_id, "institution_id": r.institution_id,
             "campus_code": r.campus_code, "program_code": r.program_code, "program_title": r.program_title,
             "level": r.level, "valid_from": r.valid_from, "valid_until": r.valid_until,
             "status": ("EXPIRED" if r.status == "APPROVED" and r.valid_until and
                        datetime.strptime(r.valid_until, "%Y-%m-%d").date() < today else r.status),
             "decision_reason": r.decision_reason} for r in rows]


@app.post("/api/v1/education/program-recognitions/{recognition_id}/decision")
def decide_program_recognition(recognition_id: str, payload: ProgramRecognitionDecisionIn,
                               actor: Actor = Depends(require("HEC_OFFICER")),
                               db: Session = Depends(db_session)):
    row = db.get(RecognizedProgram, recognition_id)
    if not row:
        raise HTTPException(status_code=404, detail="Program recognition submission not found")
    if row.status != "PENDING":
        raise HTTPException(status_code=409, detail="Only pending program recognition submissions can be decided")
    if payload.decision not in {"APPROVED", "REJECTED"}:
        raise HTTPException(status_code=422, detail="Decision must be APPROVED or REJECTED")
    row.status = payload.decision
    row.decided_by = actor.actor_id
    row.decided_at = datetime.now(timezone.utc)
    row.decision_reason = payload.reason
    audit(db, actor, "PROGRAM_RECOGNITION_DECIDED", "recognized_program", row.recognition_id,
          {"decision": payload.decision})
    db.commit()
    return {"recognition_id": row.recognition_id, "status": row.status, "decided_at": row.decided_at}


@app.post("/api/v1/education/program-recognitions/{recognition_id}/status")
def update_program_recognition_status(recognition_id: str, payload: RecognitionStatusIn,
                                      actor: Actor = Depends(require("HEC_OFFICER")),
                                      db: Session = Depends(db_session)):
    row = db.get(RecognizedProgram, recognition_id)
    if not row:
        raise HTTPException(status_code=404, detail="Program recognition not found")
    transitions = {"SUSPEND": ("APPROVED", "SUSPENDED"), "REINSTATE": ("SUSPENDED", "APPROVED")}
    if payload.action not in transitions:
        raise HTTPException(status_code=422, detail="Action must be SUSPEND or REINSTATE")
    expected, target = transitions[payload.action]
    if row.status != expected:
        raise HTTPException(status_code=409, detail=f"Program recognition must be {expected} before this action")
    row.status = target
    row.decided_by = actor.actor_id
    row.decided_at = datetime.now(timezone.utc)
    row.decision_reason = payload.reason
    audit(db, actor, "PROGRAM_RECOGNITION_SUSPENDED" if payload.action == "SUSPEND" else "PROGRAM_RECOGNITION_REINSTATED", "recognized_program", row.recognition_id,
          {"from_status": expected, "to_status": target, "reason": payload.reason})
    db.commit()
    return {"recognition_id": row.recognition_id, "status": row.status, "decided_at": row.decided_at}


@app.post("/api/v1/education/students", status_code=201)
def register_student(payload: StudentIn, actor: Actor = Depends(require("SCHOOL_REGISTRAR", "MADRASA_REGISTRAR", "UNIVERSITY_REGISTRAR")), db: Session = Depends(db_session)):
    allowed = {"SCHOOL"} if actor.role == "SCHOOL_REGISTRAR" else {"MADRASA"} if actor.role == "MADRASA_REGISTRAR" else {"UNIVERSITY"}
    institution = owned_institution(db, actor, allowed)
    student_ref = payload.student_ref or f"SYN-STU-{uuid.uuid4().hex[:20].upper()}"
    identity_subject_ref = payload.identity_subject_ref or f"SYN-SUBJECT-{uuid.uuid4().hex[:20].upper()}"
    ensure_synthetic(student_ref, identity_subject_ref)
    if db.get(Student, student_ref) or db.scalar(select(Student).where(Student.identity_subject_ref == identity_subject_ref)):
        raise HTTPException(status_code=409, detail="Student reference already registered")
    row = Student(student_ref=student_ref, identity_subject_ref=identity_subject_ref,
                  display_name=payload.display_name, date_of_birth=payload.date_of_birth,
                  data_classification="SYNTHETIC")
    db.add(row)
    db.add(StudentInstitutionLink(student_ref=row.student_ref, institution_id=institution.institution_id))
    audit(db, actor, "STUDENT_REGISTERED", "student", row.student_ref, {"institution_id": institution.institution_id})
    db.commit()
    return {"student_ref": row.student_ref, "data_classification": row.data_classification}


@app.post("/api/v1/education/enrollments", status_code=201)
def create_enrollment(payload: EnrollmentIn, actor: Actor = Depends(require("SCHOOL_REGISTRAR", "MADRASA_REGISTRAR", "BOARD_OFFICER", "MADRASA_BOARD_OFFICER", "UNIVERSITY_REGISTRAR")), db: Session = Depends(db_session)):
    allowed_institutions = ({"SCHOOL"} if actor.role == "SCHOOL_REGISTRAR" else {"MADRASA"} if actor.role == "MADRASA_REGISTRAR" else {"BISE", "FBISE", "BBTE"} if actor.role == "BOARD_OFFICER" else {"WIFAQ_UL_MADARIS"} if actor.role == "MADRASA_BOARD_OFFICER" else {"UNIVERSITY"})
    institution = owned_institution(db, actor, allowed_institutions)
    if not db.get(Student, payload.student_ref):
        raise HTTPException(status_code=404, detail="Student not found")
    allowed_levels = ({"PRIMARY", "MIDDLE", "MATRIC", "INTERMEDIATE"} if institution.institution_type == "SCHOOL" else {"MUTAWASSITA", "SANVIA_AAMA", "SANVIA_KHASA", "SHAHADAT_UL_ALIA", "SHAHADAT_UL_ALAMIA"} if institution.institution_type == "MADRASA" else {"MATRIC", "INTERMEDIATE"} if institution.institution_type in {"BISE", "FBISE"} else {"DAE", "D_COM"} if institution.institution_type == "BBTE" else {"MUTAWASSITA", "SANVIA_AAMA", "SANVIA_KHASA", "SHAHADAT_UL_ALIA", "SHAHADAT_UL_ALAMIA"} if institution.institution_type == "WIFAQ_UL_MADARIS" else {"UNDERGRADUATE", "POSTGRADUATE", "DOCTORAL"})
    if payload.level not in allowed_levels:
        raise HTTPException(status_code=422, detail="Education level is not valid for this institution type")
    if actor.role in {"BOARD_OFFICER", "MADRASA_BOARD_OFFICER"} and institution.institution_type in {"FBISE", "WIFAQ_UL_MADARIS"}:
        source_type = "SCHOOL" if institution.institution_type == "FBISE" else "MADRASA"
        linked = db.scalar(select(StudentInstitutionLink).join(
            InstitutionBoardAffiliation, InstitutionBoardAffiliation.institution_id == StudentInstitutionLink.institution_id
        ).join(Institution, Institution.institution_id == StudentInstitutionLink.institution_id).where(
            StudentInstitutionLink.student_ref == payload.student_ref,
            Institution.institution_type == source_type,
            InstitutionBoardAffiliation.board_institution_id == institution.institution_id,
            InstitutionBoardAffiliation.status == "ACTIVE"))
        if not linked:
            raise HTTPException(status_code=403, detail=f"Student must be registered at an institution affiliated with this {institution.institution_type} board")
    if institution.institution_type == "UNIVERSITY":
        if not payload.campus_code:
            raise HTTPException(status_code=422, detail="University enrollments require a campus_code")
        campus = db.scalar(select(UniversityCampus).where(
            UniversityCampus.institution_id == institution.institution_id,
            UniversityCampus.campus_code == payload.campus_code,
            UniversityCampus.status == "APPROVED"))
        if not campus:
            raise HTTPException(status_code=409, detail="Enrollment campus is not HEC-approved")
        try:
            enrollment_start = datetime.strptime(payload.start_date, "%Y-%m-%d").date()
        except ValueError:
            raise HTTPException(status_code=422, detail="Enrollment start_date must use YYYY-MM-DD")
        approvals = db.scalars(select(RecognizedProgram).where(
            RecognizedProgram.institution_id == institution.institution_id,
            RecognizedProgram.campus_code == payload.campus_code,
            RecognizedProgram.program_title == payload.program,
            RecognizedProgram.level == payload.level,
            RecognizedProgram.status == "APPROVED")).all()
        valid_approval = False
        for approval in approvals:
            valid_from = datetime.strptime(approval.valid_from, "%Y-%m-%d").date()
            valid_until = datetime.strptime(approval.valid_until, "%Y-%m-%d").date() if approval.valid_until else None
            if valid_from <= enrollment_start and (valid_until is None or enrollment_start <= valid_until):
                valid_approval = True
                break
        if not valid_approval:
            raise HTTPException(status_code=409, detail="University program has no HEC-approved recognition covering the enrollment start date")
    row = Enrollment(enrollment_id=str(uuid.uuid4()), student_ref=payload.student_ref, institution_id=institution.institution_id,
                     campus_code=payload.campus_code, program=payload.program, level=payload.level, start_date=payload.start_date, end_date=payload.end_date)
    db.add(row)
    audit(db, actor, "ENROLLMENT_CREATED", "enrollment", row.enrollment_id, {"student_ref": row.student_ref, "campus_code": row.campus_code})
    db.commit()
    return {"enrollment_id": row.enrollment_id, "student_ref": row.student_ref, "institution_id": row.institution_id, "campus_code": row.campus_code, "status": row.status}


@app.post("/api/v1/education/enrollments/{enrollment_id}/events", status_code=201)
def add_academic_event(enrollment_id: str, payload: AcademicEventIn, actor: Actor = Depends(require("SCHOOL_REGISTRAR", "UNIVERSITY_REGISTRAR")), db: Session = Depends(db_session)):
    institution = owned_institution(db, actor, {"SCHOOL", "UNIVERSITY"})
    enrollment = db.get(Enrollment, enrollment_id)
    if not enrollment or enrollment.institution_id != institution.institution_id:
        raise HTTPException(status_code=404, detail="Enrollment not found for this institution")
    allowed_events = {"CLASS_PROGRESSION", "ATTENDANCE_SUMMARY", "TRANSFER"} if institution.institution_type == "SCHOOL" else {"SEMESTER_RESULT", "ACADEMIC_STANDING", "GRADUATION_RECOMMENDATION", "TRANSFER"}
    if payload.event_type not in allowed_events:
        raise HTTPException(status_code=422, detail="Academic event is not valid for this institution type")
    row = AcademicEvent(event_id=str(uuid.uuid4()), enrollment_id=enrollment_id, event_type=payload.event_type,
                        academic_period=payload.academic_period, payload_json=json.dumps(payload.payload, sort_keys=True), recorded_by=actor.actor_id)
    db.add(row)
    audit(db, actor, "ACADEMIC_EVENT_RECORDED", "academic_event", row.event_id, {"enrollment_id": enrollment_id})
    db.commit()
    return {"event_id": row.event_id, "event_type": row.event_type, "recorded_at": row.recorded_at}


@app.post("/api/v1/education/enrollments/{enrollment_id}/semesters", status_code=201)
def record_university_semester(enrollment_id: str, payload: UniversitySemesterIn,
                               actor: Actor = Depends(require("UNIVERSITY_REGISTRAR")), db: Session = Depends(db_session)):
    institution = owned_institution(db, actor, {"UNIVERSITY"})
    enrollment = db.get(Enrollment, enrollment_id)
    if not enrollment or enrollment.institution_id != institution.institution_id or enrollment.level not in {"UNDERGRADUATE", "POSTGRADUATE", "DOCTORAL"}:
        raise HTTPException(status_code=404, detail="University enrollment not found")
    if payload.credits_earned > payload.credits_attempted:
        raise HTTPException(status_code=422, detail="Credits earned cannot exceed credits attempted")
    existing = db.scalar(select(UniversitySemester).where(
        UniversitySemester.enrollment_id == enrollment_id,
        UniversitySemester.academic_period == payload.academic_period))
    if existing:
        raise HTTPException(status_code=409, detail="Semester result already recorded for this academic period")
    row = UniversitySemester(semester_id=str(uuid.uuid4()), enrollment_id=enrollment_id,
                             academic_period=payload.academic_period, credits_attempted=payload.credits_attempted,
                             credits_earned=payload.credits_earned, gpa=payload.gpa, standing=payload.standing,
                             recorded_by=actor.actor_id)
    db.add(row)
    # Any new result invalidates an earlier graduation assessment.
    old_clearances = db.scalars(select(GraduationClearance).where(
        GraduationClearance.enrollment_id == enrollment_id,
        GraduationClearance.status.in_({"ELIGIBLE", "NOT_ELIGIBLE"}))).all()
    for clearance in old_clearances:
        clearance.status = "SUPERSEDED"
    audit(db, actor, "UNIVERSITY_SEMESTER_RECORDED", "university_semester", row.semester_id,
          {"enrollment_id": enrollment_id, "academic_period": row.academic_period})
    db.commit()
    return {"semester_id": row.semester_id, "academic_period": row.academic_period, "status": "RECORDED"}


@app.get("/api/v1/education/enrollments/{enrollment_id}/semesters")
def list_university_semesters(enrollment_id: str, actor: Actor = Depends(require("UNIVERSITY_REGISTRAR", "HEC_OFFICER", "STUDENT")), db: Session = Depends(db_session)):
    enrollment = db.get(Enrollment, enrollment_id)
    if not enrollment:
        raise HTTPException(status_code=404, detail="Enrollment not found")
    if actor.role == "UNIVERSITY_REGISTRAR" and enrollment.institution_id != actor.institution_id:
        raise HTTPException(status_code=404, detail="Enrollment not found for this university")
    if actor.role == "STUDENT" and enrollment.student_ref != actor.student_ref:
        raise HTTPException(status_code=404, detail="Enrollment not found for this student")
    rows = db.scalars(select(UniversitySemester).where(UniversitySemester.enrollment_id == enrollment_id).order_by(UniversitySemester.academic_period)).all()
    return [{"semester_id": r.semester_id, "academic_period": r.academic_period, "credits_attempted": r.credits_attempted,
             "credits_earned": r.credits_earned, "gpa": r.gpa, "standing": r.standing} for r in rows]


@app.post("/api/v1/education/enrollments/{enrollment_id}/graduation-assessment")
def assess_graduation(enrollment_id: str, payload: GraduationAssessmentIn,
                      actor: Actor = Depends(require("UNIVERSITY_REGISTRAR")), db: Session = Depends(db_session)):
    institution = owned_institution(db, actor, {"UNIVERSITY"})
    enrollment = db.get(Enrollment, enrollment_id)
    if not enrollment or enrollment.institution_id != institution.institution_id:
        raise HTTPException(status_code=404, detail="Enrollment not found for this university")
    semesters = db.scalars(select(UniversitySemester).where(UniversitySemester.enrollment_id == enrollment_id)).all()
    total_credits = sum(r.credits_earned for r in semesters)
    attempted = sum(r.credits_attempted for r in semesters)
    weighted_gpa = (sum(r.gpa * r.credits_attempted for r in semesters) / attempted) if attempted else 0.0
    eligible = bool(semesters) and total_credits >= payload.minimum_credits and weighted_gpa >= payload.minimum_gpa
    reason = ("Minimum credit and GPA thresholds met" if eligible else
              f"Requirements not met: earned {total_credits:g}/{payload.minimum_credits:g} credits; CGPA {weighted_gpa:.2f}/{payload.minimum_gpa:.2f}")
    row = GraduationClearance(clearance_id=str(uuid.uuid4()), enrollment_id=enrollment_id,
                              total_credits_earned=total_credits, cumulative_gpa=weighted_gpa,
                              minimum_credits=payload.minimum_credits, minimum_gpa=payload.minimum_gpa,
                              status="ELIGIBLE" if eligible else "NOT_ELIGIBLE",
                              assessed_by=actor.actor_id, assessment_reason=reason)
    db.add(row)
    audit(db, actor, "GRADUATION_ASSESSED", "graduation_clearance", row.clearance_id,
          {"enrollment_id": enrollment_id, "status": row.status, "credits": total_credits, "cgpa": weighted_gpa})
    db.commit()
    return {"clearance_id": row.clearance_id, "status": row.status, "total_credits_earned": total_credits,
            "cumulative_gpa": round(weighted_gpa, 3), "assessment_reason": reason}


@app.post("/api/v1/education/credentials", status_code=201)
def issue_credential(payload: CredentialIn, actor: Actor = Depends(require("BOARD_OFFICER", "MADRASA_BOARD_OFFICER", "UNIVERSITY_REGISTRAR")), db: Session = Depends(db_session)):
    allowed = {"BISE", "FBISE", "BBTE"} if actor.role == "BOARD_OFFICER" else {"WIFAQ_UL_MADARIS"} if actor.role == "MADRASA_BOARD_OFFICER" else {"UNIVERSITY"}
    institution = owned_institution(db, actor, allowed)
    enrollment = db.get(Enrollment, payload.enrollment_id)
    if not enrollment:
        raise HTTPException(status_code=404, detail="Enrollment not found")
    if actor.role in {"BOARD_OFFICER", "MADRASA_BOARD_OFFICER"}:
        if enrollment.institution_id != institution.institution_id:
            raise HTTPException(status_code=403, detail="Board may issue credentials only for its own examination enrollments")
        if institution.institution_type in {"BISE", "FBISE"}:
            if enrollment.level not in {"MATRIC", "INTERMEDIATE"} or payload.credential_type not in {"MATRIC_CERTIFICATE", "INTERMEDIATE_CERTIFICATE"}:
                raise HTTPException(status_code=403, detail="BISE/FBISE may issue only their own Matric/Intermediate examination credentials")
            if payload.credential_type == "MATRIC_CERTIFICATE" and enrollment.level != "MATRIC":
                raise HTTPException(status_code=422, detail="Matric credential requires a Matric enrollment")
            if payload.credential_type == "INTERMEDIATE_CERTIFICATE" and enrollment.level != "INTERMEDIATE":
                raise HTTPException(status_code=422, detail="Intermediate credential requires an Intermediate enrollment")
        elif institution.institution_type == "WIFAQ_UL_MADARIS":
            expected = {"SANVIA_AAMA": "SANVIA_AAMA_CERTIFICATE", "SANVIA_KHASA": "SANVIA_KHASA_CERTIFICATE", "SHAHADAT_UL_ALIA": "SHAHADAT_UL_ALIA_CERTIFICATE", "SHAHADAT_UL_ALAMIA": "SHAHADAT_UL_ALAMIA_CERTIFICATE"}
            if expected.get(enrollment.level) != payload.credential_type:
                raise HTTPException(status_code=403, detail="Wifaq may issue only the qualification certificate matching its own madrasa examination enrollment")
        elif institution.institution_type == "BBTE":
            if enrollment.level not in {"DAE", "D_COM"} or payload.credential_type not in {"DAE_DIPLOMA", "D_COM_DIPLOMA"}:
                raise HTTPException(status_code=403, detail="BBTE may issue only its supported technical diploma credentials")
            if payload.credential_type == "DAE_DIPLOMA" and enrollment.level != "DAE":
                raise HTTPException(status_code=422, detail="DAE diploma requires a DAE enrollment")
            if payload.credential_type == "D_COM_DIPLOMA" and enrollment.level != "D_COM":
                raise HTTPException(status_code=422, detail="D.Com diploma requires a D.Com enrollment")
        else:
            raise HTTPException(status_code=403, detail="Board officer must be bound to a supported examination board")
    elif enrollment.institution_id != institution.institution_id or payload.credential_type not in {"TRANSCRIPT", "DEGREE", "DIPLOMA"}:
        raise HTTPException(status_code=403, detail="University may issue credentials only for its own enrollments")
    elif payload.credential_type == "DEGREE":
        clearance = db.scalar(select(GraduationClearance).where(
            GraduationClearance.enrollment_id == enrollment.enrollment_id,
            GraduationClearance.status == "ELIGIBLE").order_by(GraduationClearance.assessed_at.desc()))
        if not clearance:
            raise HTTPException(status_code=409, detail="Degree issuance requires a current eligible graduation assessment")
    if len(payload.source_hash) != 64 or any(c not in "0123456789abcdefABCDEF" for c in payload.source_hash):
        raise HTTPException(status_code=422, detail="source_hash must be a SHA-256 hex digest")
    row = Credential(credential_id=str(uuid.uuid4()), student_ref=enrollment.student_ref, enrollment_id=enrollment.enrollment_id,
                     issuer_institution_id=institution.institution_id, **payload.model_dump(exclude={"enrollment_id"}), verification_status="PENDING",
                     data_classification="SYNTHETIC")
    db.add(row)
    audit(db, actor, "CREDENTIAL_ISSUED", "credential", row.credential_id, {"credential_type": row.credential_type})
    db.commit()
    return {"credential_id": row.credential_id, "verification_status": row.verification_status, "data_classification": "SYNTHETIC"}


@app.post("/api/v1/education/credentials/{credential_id}/verify")
def verify_credential(credential_id: str, payload: VerificationIn, actor: Actor = Depends(require("BOARD_OFFICER", "MADRASA_BOARD_OFFICER", "UNIVERSITY_REGISTRAR")), db: Session = Depends(db_session)):
    credential = db.get(Credential, credential_id)
    if not credential:
        raise HTTPException(status_code=404, detail="Credential not found")
    issuer = db.get(Institution, credential.issuer_institution_id)
    expected_role = "BOARD_OFFICER" if issuer and issuer.institution_type in {"BISE", "FBISE", "BBTE"} else "MADRASA_BOARD_OFFICER" if issuer and issuer.institution_type == "WIFAQ_UL_MADARIS" else "UNIVERSITY_REGISTRAR" if issuer and issuer.institution_type == "UNIVERSITY" else None
    if actor.role != expected_role or actor.institution_id != credential.issuer_institution_id:
        raise HTTPException(status_code=403, detail="Only the issuing board or university may verify its own source record")
    if payload.decision not in {"VERIFIED", "REJECTED"}:
        raise HTTPException(status_code=422, detail="Decision must be VERIFIED or REJECTED")
    if credential.verification_status != "PENDING":
        raise HTTPException(status_code=409, detail="Credential has already received a verification decision")
    credential.verification_status = payload.decision
    credential.verified_by = actor.actor_id
    credential.verified_at = datetime.now(timezone.utc)
    credential.verification_reason = payload.reason
    audit(db, actor, "CREDENTIAL_VERIFICATION_DECIDED", "credential", credential_id, {"decision": payload.decision})
    db.commit()
    return {"credential_id": credential_id, "verification_status": credential.verification_status, "verified_at": credential.verified_at}


@app.post("/api/v1/education/credentials/{credential_id}/revoke")
def revoke_credential(credential_id: str, payload: CredentialRevocationIn,
                     actor: Actor = Depends(require("BOARD_OFFICER", "MADRASA_BOARD_OFFICER", "UNIVERSITY_REGISTRAR")),
                     db: Session = Depends(db_session)):
    credential = db.get(Credential, credential_id)
    if not credential:
        raise HTTPException(status_code=404, detail="Credential not found")
    issuer = db.get(Institution, credential.issuer_institution_id)
    expected_role = "BOARD_OFFICER" if issuer and issuer.institution_type in {"BISE", "FBISE", "BBTE"} else "MADRASA_BOARD_OFFICER" if issuer and issuer.institution_type == "WIFAQ_UL_MADARIS" else "UNIVERSITY_REGISTRAR" if issuer and issuer.institution_type == "UNIVERSITY" else None
    if actor.role != expected_role or actor.institution_id != credential.issuer_institution_id:
        raise HTTPException(status_code=403, detail="Only the issuing institution may revoke its credential")
    if credential.verification_status == "REVOKED":
        raise HTTPException(status_code=409, detail="Credential is already revoked")
    previous_status = credential.verification_status
    credential.verification_status = "REVOKED"
    credential.verified_by = actor.actor_id
    credential.verified_at = datetime.now(timezone.utc)
    credential.verification_reason = payload.reason
    linked_cases = db.scalars(select(CredentialAuthorityCase).where(
        CredentialAuthorityCase.credential_id == credential_id,
        CredentialAuthorityCase.status.in_({"PENDING", "APPROVED"}))).all()
    for case in linked_cases:
        previous_case_status = case.status
        case.status = "CREDENTIAL_REVOKED"
        case.decision_by = actor.actor_id
        case.decision_at = credential.verified_at
        case.decision_reason = f"Underlying credential revoked: {payload.reason}"
        audit(db, actor, "CREDENTIAL_ATTESTATION_INVALIDATED", "credential_authority_case", case.case_id,
              {"previous_status": previous_case_status, "credential_id": credential_id})
    linked_applications = db.scalars(select(IBCCApplication).where(
        IBCCApplication.credential_id == credential_id,
        IBCCApplication.status.in_({"PENDING", "APPROVED"}))).all()
    for application in linked_applications:
        previous_application_status = application.status
        application.status = "CREDENTIAL_REVOKED"
        application.decision_by = actor.actor_id
        application.decision_at = credential.verified_at
        application.decision_reason = f"Underlying credential revoked: {payload.reason}"
        audit(db, actor, "IBCC_EQUIVALENCE_INVALIDATED", "ibcc_application", application.application_id,
              {"previous_status": previous_application_status, "credential_id": credential_id})
    invalidated_prerequisite_ids = {row.application_id for row in linked_applications} | {row.case_id for row in linked_cases}
    linked_deeni = db.scalars(select(HECDeeniEquivalenceApplication).where(
        HECDeeniEquivalenceApplication.student_ref == credential.student_ref,
        HECDeeniEquivalenceApplication.status.in_({"PENDING", "APPROVED"}))).all()
    invalidated_deeni_count = 0
    for deeni_case in linked_deeni:
        evidence = json.loads(deeni_case.evidence_json)
        referenced_prerequisites = {
            evidence.get("ibcc_aama_application_id"), evidence.get("ibcc_khasa_application_id"),
            evidence.get("ibcc_aama_attestation_case_id"), evidence.get("ibcc_khasa_attestation_case_id")
        }
        if deeni_case.credential_id == credential_id or referenced_prerequisites.intersection(invalidated_prerequisite_ids):
            deeni_case.status = "CREDENTIAL_REVOKED" if deeni_case.credential_id == credential_id else "PREREQUISITE_REVOKED"
            deeni_case.decision_by = actor.actor_id
            deeni_case.decision_at = credential.verified_at
            deeni_case.decision_reason = f"Underlying sanad or IBCC prerequisite revoked: {payload.reason}"
            invalidated_deeni_count += 1
            audit(db, actor, "HEC_DEENI_EQUIVALENCE_INVALIDATED", "hec_deeni_equivalence", deeni_case.application_id,
                  {"credential_id": credential_id, "status": deeni_case.status})
    audit(db, actor, "CREDENTIAL_REVOKED", "credential", credential_id,
          {"previous_status": previous_status, "reason": payload.reason,
           "invalidated_ibcc_applications": len(linked_applications),
           "invalidated_attestation_cases": len(linked_cases),
           "invalidated_hec_deeni_applications": invalidated_deeni_count})
    db.commit()
    return {"credential_id": credential_id, "verification_status": credential.verification_status,
            "revoked_at": credential.verified_at}


@app.get("/api/v1/education/students/{student_ref}/history")
def student_history(student_ref: str, actor: Actor = Depends(require("NATIONAL_ADMIN", "SCHOOL_REGISTRAR", "MADRASA_REGISTRAR", "BOARD_OFFICER", "MADRASA_BOARD_OFFICER", "IBCC_OFFICER", "UNIVERSITY_REGISTRAR", "HEC_OFFICER")), db: Session = Depends(db_session)):
    if not student_ref.startswith("SYN-STU-"):
        raise HTTPException(status_code=404, detail="Student not found")
    student = db.get(Student, student_ref)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    if actor.role != "NATIONAL_ADMIN":
        if actor.role in {"IBCC_OFFICER", "HEC_OFFICER"}:
            raise HTTPException(status_code=403, detail="Authorities should use credential-specific verification, not unrestricted student history")
        if not actor.institution_id:
            raise HTTPException(status_code=403, detail="Institution-bound access required")
        linked = db.scalar(select(Enrollment).where(Enrollment.student_ref == student_ref, Enrollment.institution_id == actor.institution_id))
        if not linked:
            raise HTTPException(status_code=404, detail="Student history not found for this institution")
    enrollment_query = select(Enrollment).where(Enrollment.student_ref == student_ref)
    if actor.role != "NATIONAL_ADMIN":
        enrollment_query = enrollment_query.where(Enrollment.institution_id == actor.institution_id)
    enrollments = db.scalars(enrollment_query).all()
    result = []
    for enrollment in enrollments:
        events = db.scalars(select(AcademicEvent).where(AcademicEvent.enrollment_id == enrollment.enrollment_id).order_by(AcademicEvent.recorded_at)).all()
        credentials = db.scalars(select(Credential).where(Credential.enrollment_id == enrollment.enrollment_id)).all()
        result.append({"enrollment_id": enrollment.enrollment_id, "institution_id": enrollment.institution_id,
                       "program": enrollment.program, "level": enrollment.level, "status": enrollment.status,
                       "events": [{"event_id": e.event_id, "event_type": e.event_type, "academic_period": e.academic_period,
                                   "payload": json.loads(e.payload_json), "recorded_at": e.recorded_at} for e in events],
                       "credentials": [{"credential_id": c.credential_id, "credential_type": c.credential_type,
                                        "title": c.title, "verification_status": c.verification_status} for c in credentials]})
    return {"student_ref": student.student_ref, "display_name": student.display_name, "history": result, "data_classification": "SYNTHETIC"}


@app.get("/api/v1/education/credentials/{credential_id}/public-verification")
def public_verification(
    credential_id: str,
    xroad_context: XRoadCallerContext = Depends(trusted_xroad_context),
    purpose: str | None = Header(default=None, alias="X-Road-Purpose"),
    db: Session = Depends(db_session),
):
    # The caller identity comes only from trusted_xroad_context; X-Road-Client
    # request headers are intentionally ignored and cannot authenticate callers.
    decision = authorize_credential_verification(xroad_context, purpose, credential_id)
    audit_actor = Actor(
        actor_id=f"xroad:{xroad_context.client_id}",
        role="XROAD_SERVICE_CONSUMER",
        institution_id=None,
    )
    audit(db, audit_actor, "XROAD_CREDENTIAL_LOOKUP_" + decision.decision,
          "credential", credential_id, {
              "xroad_client_id": decision.client_id,
              "xroad_service_id": decision.service_id,
              "operation_id": decision.operation_id,
              "purpose": decision.purpose,
              "correlation_id": decision.correlation_id,
              "resource_ref": decision.resource_ref,
              "decision": decision.decision,
              "occurred_at": decision.occurred_at,
              "reason": decision.reason,
          })
    if not decision.allowed:
        db.commit()
        raise HTTPException(status_code=403, detail="X-Road consumer is not authorized for this credential lookup")
    credential = db.get(Credential, credential_id)
    if not credential or credential.data_classification != "SYNTHETIC":
        db.commit()
        raise HTTPException(status_code=404, detail="Synthetic credential not found")
    issuer = db.get(Institution, credential.issuer_institution_id)
    db.commit()
    return {"credential_id": credential.credential_id, "credential_type": credential.credential_type,
            "title": credential.title, "issuer": issuer.name if issuer else "Unknown",
            "award_date": credential.award_date, "verification_status": credential.verification_status,
            "data_classification": "SYNTHETIC"}


@app.get("/api/v1/education/ibcc/credentials")
def list_ibcc_board_credentials(actor: Actor = Depends(require("IBCC_OFFICER")), db: Session = Depends(db_session)):
    """List BISE-issued Matric/Intermediate credentials without student identifiers."""
    rows = db.execute(
        select(Credential, Institution)
        .join(Institution, Credential.issuer_institution_id == Institution.institution_id)
        .where(
            Institution.institution_type.in_({"BISE", "FBISE"}),
            Credential.credential_type.in_({"MATRIC_CERTIFICATE", "INTERMEDIATE_CERTIFICATE"}),
        )
        .order_by(Credential.award_date.desc())
        .limit(500)
    ).all()
    return [{
        "credential_id": credential.credential_id,
        "credential_type": credential.credential_type,
        "title": credential.title,
        "credential_number": credential.credential_number,
        "issuer": institution.name,
        "issuer_institution_id": institution.institution_id,
        "award_date": credential.award_date,
        "verification_status": credential.verification_status,
        "verification_reason": credential.verification_reason,
    } for credential, institution in rows]


def _submit_authority_case(payload: AuthorityCaseIn, actor: Actor, db: Session, authority: str):
    if not actor.student_ref or not actor.student_ref.startswith("SYN-STU-"):
        raise HTTPException(status_code=403, detail="Student API key must be bound to a synthetic student reference")
    credential = db.get(Credential, payload.credential_id)
    if not credential or credential.student_ref != actor.student_ref:
        raise HTTPException(status_code=404, detail="Credential not found for this student")
    issuer = db.get(Institution, credential.issuer_institution_id)
    allowed_types = ({"MATRIC_CERTIFICATE", "INTERMEDIATE_CERTIFICATE", "DAE_DIPLOMA", "D_COM_DIPLOMA", "SANVIA_AAMA_CERTIFICATE", "SANVIA_KHASA_CERTIFICATE"} if authority == "IBCC"
                     else {"TRANSCRIPT", "DEGREE", "DIPLOMA"})
    allowed_issuers = {"BISE", "FBISE", "BBTE", "WIFAQ_UL_MADARIS"} if authority == "IBCC" else {"UNIVERSITY"}
    if not issuer or issuer.institution_type not in allowed_issuers or credential.credential_type not in allowed_types:
        raise HTTPException(status_code=422, detail=f"{authority} attestation requires a credential within that authority's remit")
    if credential.verification_status != "VERIFIED":
        raise HTTPException(status_code=409, detail="The issuing institution must verify its source record before attestation")
    existing = db.scalar(select(CredentialAuthorityCase).where(
        CredentialAuthorityCase.credential_id == credential.credential_id,
        CredentialAuthorityCase.authority == authority,
        CredentialAuthorityCase.case_type == "ATTESTATION",
        CredentialAuthorityCase.status == "PENDING"))
    if existing:
        raise HTTPException(status_code=409, detail="A pending attestation application already exists for this credential")
    row = CredentialAuthorityCase(case_id=str(uuid.uuid4()), credential_id=credential.credential_id,
        student_ref=actor.student_ref, authority=authority, case_type="ATTESTATION",
        purpose=payload.purpose, status="PENDING")
    db.add(row)
    audit(db, actor, f"{authority}_ATTESTATION_APPLIED", "credential_authority_case", row.case_id,
          {"credential_id": credential.credential_id, "issuer_institution_id": issuer.institution_id})
    db.commit()
    return {"case_id": row.case_id, "authority": authority, "case_type": row.case_type, "status": row.status}


def _list_authority_cases(actor: Actor, db: Session, authority: str):
    query = select(CredentialAuthorityCase).where(CredentialAuthorityCase.authority == authority).order_by(CredentialAuthorityCase.created_at.desc())
    if actor.role == "STUDENT":
        if not actor.student_ref:
            raise HTTPException(status_code=403, detail="Student API key must be bound to a student reference")
        query = query.where(CredentialAuthorityCase.student_ref == actor.student_ref)
    rows = db.scalars(query.limit(300)).all()
    return [{"case_id": row.case_id, "credential_id": row.credential_id, "student_ref": row.student_ref,
             "authority": row.authority, "case_type": row.case_type, "purpose": row.purpose,
             "status": row.status, "decision_reason": row.decision_reason,
             "created_at": row.created_at, "decision_at": row.decision_at} for row in rows]


def _decide_authority_case(case_id: str, payload: AuthorityCaseDecisionIn, actor: Actor, db: Session, authority: str):
    row = db.get(CredentialAuthorityCase, case_id)
    if not row or row.authority != authority:
        raise HTTPException(status_code=404, detail="Authority attestation case not found")
    if row.status != "PENDING":
        raise HTTPException(status_code=409, detail="Attestation case has already received a decision")
    credential = db.get(Credential, row.credential_id)
    if not credential or credential.verification_status != "VERIFIED":
        raise HTTPException(status_code=409, detail="Underlying issuer credential is not currently verified")
    if payload.decision not in {"APPROVED", "REJECTED"}:
        raise HTTPException(status_code=422, detail="Decision must be APPROVED or REJECTED")
    row.status, row.decision_by = payload.decision, actor.actor_id
    row.decision_at, row.decision_reason = datetime.now(timezone.utc), payload.reason
    audit(db, actor, f"{authority}_ATTESTATION_DECIDED", "credential_authority_case", row.case_id,
          {"decision": payload.decision, "credential_id": row.credential_id})
    db.commit()
    return {"case_id": row.case_id, "authority": authority, "status": row.status, "decision_at": row.decision_at}


@app.get("/api/v1/education/ibcc/technical-credentials")
def list_ibcc_technical_credentials(actor: Actor = Depends(require("IBCC_OFFICER")), db: Session = Depends(db_session)):
    """List BBTE-issued DAE/D.Com credentials for IBCC review, without student identifiers."""
    rows = db.execute(
        select(Credential, Institution)
        .join(Institution, Credential.issuer_institution_id == Institution.institution_id)
        .where(
            Institution.institution_type == "BBTE",
            Credential.credential_type.in_({"DAE_DIPLOMA", "D_COM_DIPLOMA"}),
        )
        .order_by(Credential.award_date.desc())
        .limit(500)
    ).all()
    return [{
        "credential_id": credential.credential_id,
        "credential_type": credential.credential_type,
        "title": credential.title,
        "credential_number": credential.credential_number,
        "issuer": institution.name,
        "issuer_institution_id": institution.institution_id,
        "award_date": credential.award_date,
        "verification_status": credential.verification_status,
        "verification_reason": credential.verification_reason,
    } for credential, institution in rows]


@app.get("/api/v1/education/ibcc/madaris-credentials")
def list_ibcc_madaris_credentials(actor: Actor = Depends(require("IBCC_OFFICER")), db: Session = Depends(db_session)):
    """List Wifaq Aama/Khasa credentials eligible for separate IBCC attestation/equivalence review."""
    rows = db.execute(
        select(Credential, Institution)
        .join(Institution, Credential.issuer_institution_id == Institution.institution_id)
        .where(Institution.institution_type == "WIFAQ_UL_MADARIS",
               Credential.credential_type.in_({"SANVIA_AAMA_CERTIFICATE", "SANVIA_KHASA_CERTIFICATE"}))
        .order_by(Credential.award_date.desc()).limit(500)
    ).all()
    return [{"credential_id": c.credential_id, "credential_type": c.credential_type,
             "title": c.title, "credential_number": c.credential_number, "issuer": i.name,
             "issuer_institution_id": i.institution_id, "award_date": c.award_date,
             "verification_status": c.verification_status, "verification_reason": c.verification_reason}
            for c, i in rows]


@app.post("/api/v1/education/ibcc/attestations", status_code=201)
def submit_ibcc_attestation(payload: AuthorityCaseIn, actor: Actor = Depends(require("STUDENT")), db: Session = Depends(db_session)):
    return _submit_authority_case(payload, actor, db, "IBCC")


@app.get("/api/v1/education/ibcc/attestations")
def list_ibcc_attestations(actor: Actor = Depends(require("STUDENT", "IBCC_OFFICER")), db: Session = Depends(db_session)):
    return _list_authority_cases(actor, db, "IBCC")


@app.post("/api/v1/education/ibcc/attestations/{case_id}/decision")
def decide_ibcc_attestation(case_id: str, payload: AuthorityCaseDecisionIn, actor: Actor = Depends(require("IBCC_OFFICER")), db: Session = Depends(db_session)):
    return _decide_authority_case(case_id, payload, actor, db, "IBCC")


@app.post("/api/v1/education/hec/attestations", status_code=201)
def submit_hec_attestation(payload: AuthorityCaseIn, actor: Actor = Depends(require("STUDENT")), db: Session = Depends(db_session)):
    return _submit_authority_case(payload, actor, db, "HEC")


@app.get("/api/v1/education/hec/attestations")
def list_hec_attestations(actor: Actor = Depends(require("STUDENT", "HEC_OFFICER")), db: Session = Depends(db_session)):
    return _list_authority_cases(actor, db, "HEC")


@app.post("/api/v1/education/hec/attestations/{case_id}/decision")
def decide_hec_attestation(case_id: str, payload: AuthorityCaseDecisionIn, actor: Actor = Depends(require("HEC_OFFICER")), db: Session = Depends(db_session)):
    return _decide_authority_case(case_id, payload, actor, db, "HEC")


HEC_APPROVED_DEENI_INSTITUTIONS = {
    "wafaq ul madaris al-arabia multan",
    "tanzeem ul madaris ahle sunnat lahore",
    "wafaq ul madaris al-salfia faisalabad",
    "wafaq ul madaris shia lahore",
    "rabitatul madaris al islamia lahore",
    "jamia islamia minhaj-ul-quran lahore",
    "jamia taleemat-e-islamia faisalabad",
    "jamia ashrafia lahore",
    "darul uloom mohammadia ghousia bhera sargodha",
    "darul uloom korangi creek karachi",
    "jamia-tur-rasheed karachi",
    "jamia tur rashid ahsanabad karachi",
    "darul uloom jamia naeemia lahore",
    "jamia al-madina karachi",
    "jamia al-dirasat al-islamia",
    "jamia binoria aalamia karachi",
    "itehad-ul-madaris al arabia pakistan",
    "itehad-ul-madaris al-islamia pakistan",
    "nizam-ul-madaris pakistan",
    "majma-ul-madaris taleem-ul-kitab wal hikmat",
    "wafaq ul madaris al-islamia al-rizvia pakistan",
    "wafaq ul madaris wal jamiaat al-deeniya al-bakistania",
    "majma ul uloom al-islamia",
    "wahdat-ul-madaris al-islamia pakistan",
    "board of islamic education",
    "kanz-ul-madaris",
}
HEC_DARS_E_NIZAMI_INSTITUTIONS = HEC_APPROVED_DEENI_INSTITUTIONS - {
    "jamia islamia minhaj-ul-quran lahore",
    "darul uloom mohammadia ghousia bhera sargodha",
}
HEC_FORMAL_MODE_INSTITUTIONS = {
    "wafaq ul madaris wal jamiaat al-deeniya al-bakistania",
    "majma ul uloom al-islamia",
    "wahdat-ul-madaris al-islamia pakistan",
    "board of islamic education",
    "kanz-ul-madaris",
    "jamia al-dirasat al-islamia",
    "darul uloom jamia naeemia lahore",
    "jamia al-madina karachi",
    "jamia binoria aalamia karachi",
    "itehad-ul-madaris al arabia pakistan",
    "itehad-ul-madaris al-islamia pakistan",
    "nizam-ul-madaris pakistan",
    "majma-ul-madaris taleem-ul-kitab wal hikmat",
    "wafaq ul madaris al-islamia al-rizvia pakistan",
    "jamia islamia minhaj ul quran lahore",
    "darul uloom mohammadia ghousia bhera sargodha",
}


def _hec_deeni_case_dict(row: HECDeeniEquivalenceApplication, issuer: Institution):
    return {
        "application_id": row.application_id, "student_ref": row.student_ref,
        "credential_id": row.credential_id, "sanad_type": row.sanad_type,
        "equivalent_to": ("Bachelor (Pass), 14 years of schooling" if row.sanad_type == "SHAHADAT_UL_ALIA"
                          else "MA Arabic/Islamic Studies, 16 years of education"),
        "scope": "Teaching Arabic/Islamic Studies and pursuing higher studies",
        "published_fee_pkr": 2000,
        "mode_of_study": row.mode_of_study, "issuer": issuer.name,
        "evidence": json.loads(row.evidence_json), "status": row.status,
        "decision_reason": row.decision_reason, "created_at": row.created_at,
        "decision_at": row.decision_at,
    }


@app.post("/api/v1/education/hec/deeni-equivalence", status_code=201)
def submit_hec_deeni_equivalence(payload: HECDeeniEquivalenceIn,
        actor: Actor = Depends(require("STUDENT")), db: Session = Depends(db_session)):
    if not actor.student_ref or not actor.student_ref.startswith("SYN-STU-"):
        raise HTTPException(status_code=403, detail="Student API key must be bound to a synthetic student reference")
    credential = db.get(Credential, payload.credential_id)
    if not credential or credential.student_ref != actor.student_ref:
        raise HTTPException(status_code=404, detail="Credential not found for this student")
    issuer = db.get(Institution, credential.issuer_institution_id)
    if not issuer or issuer.institution_type != "WIFAQ_UL_MADARIS":
        raise HTTPException(status_code=422, detail="HEC Deeni Asnad equivalence requires a sanad issued by an approved Deeni institution")
    normalized_issuer = " ".join(issuer.name.casefold().replace(",", " ").replace(".", " ").replace("-", " ").split())
    approved_names = {" ".join(name.replace("-", " ").split()) for name in HEC_APPROVED_DEENI_INSTITUTIONS}
    formal_mode_names = {" ".join(name.replace("-", " ").split()) for name in HEC_FORMAL_MODE_INSTITUTIONS}
    dars_mode_names = {" ".join(name.replace("-", " ").split()) for name in HEC_DARS_E_NIZAMI_INSTITUTIONS}
    if normalized_issuer not in approved_names:
        raise HTTPException(status_code=422, detail="Issuing Wafaq/Deeni institution is not on HEC's published approved-institution list")
    if payload.mode_of_study == "DARS_E_NIZAMI" and normalized_issuer not in dars_mode_names:
        raise HTTPException(status_code=422, detail="HEC's Dars-e-Nizami mode is not listed for this Deeni institution; use its published formal-study mode where applicable")
    if credential.verification_status != "VERIFIED":
        raise HTTPException(status_code=409, detail="The issuing Wafaq must verify its sanad before HEC application")
    expected_types = {
        "SHAHADAT_UL_ALIA_CERTIFICATE": "SHAHADAT_UL_ALIA",
        "SHAHADAT_UL_ALAMIA_CERTIFICATE": "SHAHADAT_UL_ALAMIA",
    }
    sanad_type = expected_types.get(credential.credential_type)
    if not sanad_type:
        raise HTTPException(status_code=422, detail="HEC Deeni equivalence accepts Shahadatul Alia or Shahadatul Almiya credentials only")
    if payload.mode_of_study not in {"DARS_E_NIZAMI", "FORMAL_EDUCATION"}:
        raise HTTPException(status_code=422, detail="Unsupported HEC-approved mode of Deeni study")
    if payload.mode_of_study == "FORMAL_EDUCATION" and normalized_issuer not in formal_mode_names:
        raise HTTPException(status_code=422, detail="HEC's formal Matric/Intermediate/Bachelor mode is not listed for this Deeni institution")
    common = (payload.e02_verified_by_nazim and payload.identity_details_match and
              payload.sanad_copies_verified and payload.kashful_darajat_verified and
              payload.yearwise_kashful_darajat_verified and payload.originals_submitted_by_courier)
    if not common:
        raise HTTPException(status_code=422, detail="HEC requires verified E-02, matching identity details, sanad copies, Kashful Darajat, year-wise study record and courier submission of originals")
    if sanad_type == "SHAHADAT_UL_ALIA":
        if not (payload.ibcc_aama_application_id and payload.ibcc_khasa_application_id):
            raise HTTPException(status_code=422, detail="Shahadatul Alia requires IBCC equivalence applications for both Sanvia Aama and Sanvia Khasa")
        for app_id, expected in ((payload.ibcc_aama_application_id, "SANVIA_AAMA_CERTIFICATE"),
                                 (payload.ibcc_khasa_application_id, "SANVIA_KHASA_CERTIFICATE")):
            app_row = db.get(IBCCApplication, app_id)
            app_credential = db.get(Credential, app_row.credential_id) if app_row else None
            expected_equivalence = "SSC" if expected == "SANVIA_AAMA_CERTIFICATE" else "HSSC"
            if not app_row or app_row.student_ref != actor.student_ref or app_row.status != "APPROVED" or app_row.requested_equivalence.upper() != expected_equivalence or not app_credential or app_credential.credential_type != expected or app_credential.verification_status != "VERIFIED":
                raise HTTPException(status_code=422, detail="Both Aama and Khasa IBCC equivalence decisions must be approved for this student")
        if not (payload.bachelor_english_passed and payload.bachelor_pakistan_studies_passed):
            raise HTTPException(status_code=422, detail="Shahadatul Alia requires Bachelor-level English and Pakistan Studies passes from an HEC-recognized university/DAI")
    else:
        if not payload.gazette_notification_verified:
            raise HTTPException(status_code=422, detail="Shahadatul Almiya requires the approved institution's Gazette Notification and verified E-02")
        if payload.mode_of_study == "DARS_E_NIZAMI":
            if not (payload.ibcc_aama_attestation_case_id and payload.ibcc_khasa_attestation_case_id):
                raise HTTPException(status_code=422, detail="Shahadatul Almiya requires IBCC verification/attestation of Sanvia Aama and Khasa")
            for case_id, expected in ((payload.ibcc_aama_attestation_case_id, "SANVIA_AAMA_CERTIFICATE"),
                                      (payload.ibcc_khasa_attestation_case_id, "SANVIA_KHASA_CERTIFICATE")):
                case = db.get(CredentialAuthorityCase, case_id)
                case_credential = db.get(Credential, case.credential_id) if case else None
                if not case or case.authority != "IBCC" or case.case_type != "ATTESTATION" or case.status != "APPROVED" or case.student_ref != actor.student_ref or not case_credential or case_credential.credential_type != expected:
                    raise HTTPException(status_code=422, detail="IBCC must have approved attestation/verification for both Aama and Khasa sanads")
        else:
            if not (payload.formal_matric_verified and payload.formal_intermediate_verified and payload.formal_bachelor_verified):
                raise HTTPException(status_code=422, detail="This HEC-approved mode requires verified Matric, Intermediate and Bachelor records before Almiya")
    periods = {item.sanad: item for item in payload.sanad_periods}
    expected_periods = ({"SANVIA_AAMA", "SANVIA_KHASA", "SHAHADAT_UL_ALIA"} if sanad_type == "SHAHADAT_UL_ALIA"
                        else {"SANVIA_AAMA", "SANVIA_KHASA", "SHAHADAT_UL_ALIA", "SHAHADAT_UL_ALAMIA"})
    if payload.mode_of_study == "DARS_E_NIZAMI" and (set(periods) != expected_periods or len(periods) != len(payload.sanad_periods)):
        raise HTTPException(status_code=422, detail="Provide year-wise start and completion dates for every required Deeni sanad")
    if periods:
        ordered = [periods[name] for name in ["SANVIA_AAMA", "SANVIA_KHASA", "SHAHADAT_UL_ALIA", "SHAHADAT_UL_ALAMIA"] if name in periods]
        parsed = []
        for period in ordered:
            try:
                start = datetime.strptime(period.start_date, "%Y-%m-%d").date()
                end = datetime.strptime(period.end_date, "%Y-%m-%d").date()
            except ValueError:
                raise HTTPException(status_code=422, detail="Sanad study dates must use YYYY-MM-DD")
            if end <= start or (end - start).days < 730:
                raise HTTPException(status_code=422, detail="HEC requires at least two years of study duration for each sanad")
            parsed.append((start, end))
        if sanad_type == "SHAHADAT_UL_ALAMIA":
            for previous, current in zip(parsed, parsed[1:]):
                if (current[0] - previous[1]).days < 730:
                    raise HTTPException(status_code=422, detail="HEC's approved Almiya mode requires a two-year gap between successive sanad examinations")
    existing = db.scalar(select(HECDeeniEquivalenceApplication).where(
        HECDeeniEquivalenceApplication.credential_id == credential.credential_id,
        HECDeeniEquivalenceApplication.status == "PENDING"))
    if existing:
        raise HTTPException(status_code=409, detail="A pending HEC Deeni equivalence application already exists for this sanad")
    evidence = payload.model_dump(exclude={"credential_id"})
    row = HECDeeniEquivalenceApplication(application_id=str(uuid.uuid4()), student_ref=actor.student_ref,
        credential_id=credential.credential_id, sanad_type=sanad_type,
        mode_of_study=payload.mode_of_study, evidence_json=json.dumps(evidence, sort_keys=True), status="PENDING")
    db.add(row)
    audit(db, actor, "HEC_DEENI_EQUIVALENCE_APPLIED", "hec_deeni_equivalence", row.application_id,
          {"credential_id": credential.credential_id, "sanad_type": sanad_type, "issuer_institution_id": issuer.institution_id})
    db.commit()
    return {"application_id": row.application_id, "sanad_type": row.sanad_type,
            "equivalent_to": ("Bachelor (Pass), 14 years of schooling" if row.sanad_type == "SHAHADAT_UL_ALIA"
                              else "MA Arabic/Islamic Studies, 16 years of education"),
            "scope": "Teaching Arabic/Islamic Studies and pursuing higher studies",
            "published_fee_pkr": 2000, "mode_of_study": row.mode_of_study,
            "status": row.status, "data_classification": "SYNTHETIC"}


@app.get("/api/v1/education/hec/deeni-equivalence")
def list_hec_deeni_equivalence(actor: Actor = Depends(require("STUDENT", "HEC_OFFICER")),
        db: Session = Depends(db_session)):
    query = select(HECDeeniEquivalenceApplication).order_by(HECDeeniEquivalenceApplication.created_at.desc())
    if actor.role == "STUDENT":
        if not actor.student_ref:
            raise HTTPException(status_code=403, detail="Student API key must be bound to a student reference")
        query = query.where(HECDeeniEquivalenceApplication.student_ref == actor.student_ref)
    rows = db.scalars(query.limit(300)).all()
    return [_hec_deeni_case_dict(row, db.get(Institution, db.get(Credential, row.credential_id).issuer_institution_id))
            for row in rows]


@app.post("/api/v1/education/hec/deeni-equivalence/{application_id}/decision")
def decide_hec_deeni_equivalence(application_id: str, payload: AuthorityCaseDecisionIn,
        actor: Actor = Depends(require("HEC_OFFICER")), db: Session = Depends(db_session)):
    row = db.get(HECDeeniEquivalenceApplication, application_id)
    if not row:
        raise HTTPException(status_code=404, detail="HEC Deeni equivalence application not found")
    if row.status != "PENDING":
        raise HTTPException(status_code=409, detail="Only pending HEC Deeni equivalence applications can be decided")
    if payload.decision not in {"APPROVED", "REJECTED"}:
        raise HTTPException(status_code=422, detail="Decision must be APPROVED or REJECTED")
    credential = db.get(Credential, row.credential_id)
    if not credential or credential.verification_status != "VERIFIED":
        raise HTTPException(status_code=409, detail="Underlying Wafaq sanad must remain issuer-verified")
    evidence = json.loads(row.evidence_json)
    if row.sanad_type == "SHAHADAT_UL_ALIA":
        prerequisites = ((evidence.get("ibcc_aama_application_id"), "SANVIA_AAMA_CERTIFICATE", "SSC"),
                         (evidence.get("ibcc_khasa_application_id"), "SANVIA_KHASA_CERTIFICATE", "HSSC"))
        for app_id, credential_type, equivalence in prerequisites:
            prerequisite = db.get(IBCCApplication, app_id) if app_id else None
            prerequisite_credential = db.get(Credential, prerequisite.credential_id) if prerequisite else None
            if not prerequisite or prerequisite.status != "APPROVED" or prerequisite.student_ref != row.student_ref or prerequisite.requested_equivalence.upper() != equivalence or not prerequisite_credential or prerequisite_credential.credential_type != credential_type or prerequisite_credential.verification_status != "VERIFIED":
                raise HTTPException(status_code=409, detail="An IBCC Aama/Khasa equivalence prerequisite is no longer valid")
    elif row.mode_of_study == "DARS_E_NIZAMI":
        for case_id, credential_type in ((evidence.get("ibcc_aama_attestation_case_id"), "SANVIA_AAMA_CERTIFICATE"),
                                         (evidence.get("ibcc_khasa_attestation_case_id"), "SANVIA_KHASA_CERTIFICATE")):
            prerequisite = db.get(CredentialAuthorityCase, case_id) if case_id else None
            prerequisite_credential = db.get(Credential, prerequisite.credential_id) if prerequisite else None
            if not prerequisite or prerequisite.authority != "IBCC" or prerequisite.case_type != "ATTESTATION" or prerequisite.status != "APPROVED" or prerequisite.student_ref != row.student_ref or not prerequisite_credential or prerequisite_credential.credential_type != credential_type or prerequisite_credential.verification_status != "VERIFIED":
                raise HTTPException(status_code=409, detail="An IBCC Aama/Khasa attestation prerequisite is no longer valid")
    row.status, row.decision_by = payload.decision, actor.actor_id
    row.decision_at, row.decision_reason = datetime.now(timezone.utc), payload.reason
    audit(db, actor, "HEC_DEENI_EQUIVALENCE_DECIDED", "hec_deeni_equivalence", row.application_id,
          {"decision": payload.decision, "credential_id": row.credential_id, "sanad_type": row.sanad_type})
    db.commit()
    return {"application_id": row.application_id, "status": row.status, "decision_at": row.decision_at}


@app.post("/api/v1/education/ibcc/applications", status_code=201)
def submit_ibcc_application(payload: IBCCApplicationIn, actor: Actor = Depends(require("STUDENT")), db: Session = Depends(db_session)):
    if not actor.student_ref or not actor.student_ref.startswith("SYN-STU-"):
        raise HTTPException(status_code=403, detail="Student API key must be bound to a synthetic student reference")
    credential = db.get(Credential, payload.credential_id)
    if not credential or credential.student_ref != actor.student_ref:
        raise HTTPException(status_code=404, detail="Credential not found for this student")
    issuer = db.get(Institution, credential.issuer_institution_id)
    eligible_board = issuer and issuer.institution_type in {"BISE", "FBISE"} and credential.credential_type in {"MATRIC_CERTIFICATE", "INTERMEDIATE_CERTIFICATE"}
    eligible_madrasa = issuer and issuer.institution_type == "WIFAQ_UL_MADARIS" and credential.credential_type in {"SANVIA_AAMA_CERTIFICATE", "SANVIA_KHASA_CERTIFICATE"}
    if not (eligible_board or eligible_madrasa):
        raise HTTPException(status_code=422, detail="IBCC equivalence applications require eligible BISE/FBISE SSC-HSSC or Wifaq Sanvia Aama/Khasa credentials")
    if credential.verification_status != "VERIFIED":
        raise HTTPException(status_code=409, detail="Issuing board must verify the source record before equivalence application")
    supplied_subjects = {subject.strip().upper().replace(" ", "_") for subject in payload.additional_subjects_passed if subject.strip()}
    if credential.credential_type == "SANVIA_AAMA_CERTIFICATE":
        required_subjects = {"URDU", "ENGLISH", "PAKISTAN_STUDIES"}
        if not required_subjects.issubset(supplied_subjects):
            raise HTTPException(status_code=422, detail="IBCC Sanvia Aama equivalence requires Urdu, English and Pakistan Studies passes")
    elif credential.credential_type == "SANVIA_KHASA_CERTIFICATE":
        core_subjects = {"URDU", "ENGLISH"}
        electives = supplied_subjects - core_subjects
        if not core_subjects.issubset(supplied_subjects) or len(electives) < 2:
            raise HTTPException(status_code=422, detail="IBCC Sanvia Khasa equivalence requires Urdu, English and two passed HSSC elective subjects")
    if eligible_madrasa and payload.requested_equivalence.upper() != ("SSC" if credential.credential_type == "SANVIA_AAMA_CERTIFICATE" else "HSSC"):
        raise HTTPException(status_code=422, detail="Sanvia Aama maps to the SSC equivalence route and Sanvia Khasa to HSSC")
    existing = db.scalar(select(IBCCApplication).where(IBCCApplication.credential_id == payload.credential_id, IBCCApplication.status == "PENDING"))
    if existing:
        raise HTTPException(status_code=409, detail="A pending application already exists for this credential")
    row = IBCCApplication(application_id=str(uuid.uuid4()), student_ref=actor.student_ref, credential_id=credential.credential_id,
                          requested_equivalence=payload.requested_equivalence, purpose=payload.purpose, status="PENDING")
    db.add(row)
    db.add(IBCCApplicationEvidence(application_id=row.application_id,
        additional_subjects_json=json.dumps(sorted(supplied_subjects))))
    audit(db, actor, "IBCC_EQUIVALENCE_APPLIED", "ibcc_application", row.application_id,
          {"credential_id": credential.credential_id, "requested_equivalence": row.requested_equivalence})
    db.commit()
    return {"application_id": row.application_id, "status": row.status, "data_classification": "SYNTHETIC"}


@app.get("/api/v1/education/ibcc/applications")
def list_ibcc_applications(actor: Actor = Depends(require("STUDENT", "IBCC_OFFICER")), db: Session = Depends(db_session)):
    query = select(IBCCApplication).order_by(IBCCApplication.created_at.desc())
    if actor.role == "STUDENT":
        if not actor.student_ref:
            raise HTTPException(status_code=403, detail="Student API key must be bound to a student reference")
        query = query.where(IBCCApplication.student_ref == actor.student_ref)
    rows = db.scalars(query.limit(200)).all()
    return [{"application_id": row.application_id, "credential_id": row.credential_id, "requested_equivalence": row.requested_equivalence,
             "purpose": row.purpose, "additional_subjects_passed": (json.loads(db.get(IBCCApplicationEvidence, row.application_id).additional_subjects_json) if db.get(IBCCApplicationEvidence, row.application_id) else []), "status": row.status, "decision_reason": row.decision_reason,
             "created_at": row.created_at, "decision_at": row.decision_at} for row in rows]


@app.post("/api/v1/education/ibcc/applications/{application_id}/decision")
def decide_ibcc_application(application_id: str, payload: IBCCDecisionIn,
                             actor: Actor = Depends(require("IBCC_OFFICER")), db: Session = Depends(db_session)):
    row = db.get(IBCCApplication, application_id)
    if not row:
        raise HTTPException(status_code=404, detail="IBCC application not found")
    if row.status != "PENDING":
        raise HTTPException(status_code=409, detail="Application has already received a decision")
    if payload.decision not in {"APPROVED", "REJECTED"}:
        raise HTTPException(status_code=422, detail="Decision must be APPROVED or REJECTED")
    row.status = payload.decision
    row.decision_by = actor.actor_id
    row.decision_at = datetime.now(timezone.utc)
    row.decision_reason = payload.reason
    audit(db, actor, "IBCC_EQUIVALENCE_DECIDED", "ibcc_application", row.application_id, {"decision": payload.decision})
    db.commit()
    return {"application_id": row.application_id, "status": row.status, "decision_at": row.decision_at}


@app.get("/api/v1/education/audit")
def audit_log(actor: Actor = Depends(require("NATIONAL_ADMIN")), db: Session = Depends(db_session)):
    rows = db.scalars(select(AuditEvent).order_by(AuditEvent.occurred_at.desc()).limit(500)).all()
    return [{"event_id": e.event_id, "actor_id": e.actor_id, "action": e.action, "resource_type": e.resource_type,
             "resource_id": e.resource_id, "occurred_at": e.occurred_at, "details": json.loads(e.details)} for e in rows]




@app.post("/api/v1/education/staff-accounts/school", status_code=201)
def create_school_staff_account(payload: StaffAccountIn, actor: Actor = Depends(require("NATIONAL_ADMIN", "BALOCHISTAN_DIRECTORATE", "BALOCHISTAN_DEO")), db: Session = Depends(db_session)):
    """Provision one individually revocable school registrar key; reveal it only once."""
    institution = db.get(Institution, payload.institution_id)
    if not institution or institution.institution_type != "SCHOOL" or institution.recognition_status != "RECOGNIZED":
        raise HTTPException(status_code=404, detail="Recognized school not found")
    if actor.role in {"BALOCHISTAN_DIRECTORATE", "BALOCHISTAN_DEO"} and institution.province.casefold() != "balochistan":
        raise HTTPException(status_code=403, detail="Balochistan education authority may provision staff only for provincial schools")
    if actor.role == "BALOCHISTAN_DEO":
        district = _balochistan_deo_district(db, actor)
        school_scope = db.get(InstitutionAdministrativeScope, institution.institution_id)
        if not school_scope or school_scope.district != district:
            raise HTTPException(status_code=403, detail="DEO may provision staff only for schools in its assigned district")
    raw_token = secrets.token_urlsafe(32)
    row = StaffAccount(staff_id=str(uuid.uuid4()), actor_id=payload.actor_id, role="SCHOOL_REGISTRAR",
                       institution_id=institution.institution_id,
                       token_hash=hashlib.sha256(raw_token.encode("utf-8")).hexdigest(), active=True)
    db.add(row)
    audit(db, actor, "SCHOOL_STAFF_ACCOUNT_CREATED", "staff_account", row.staff_id,
          {"institution_id": institution.institution_id, "role": row.role, "actor_id": row.actor_id})
    db.commit()
    return {"staff_id": row.staff_id, "actor_id": row.actor_id, "role": row.role,
            "institution_id": row.institution_id, "api_key": raw_token,
            "warning": "Copy this key now. It cannot be retrieved again.", "data_classification": "SYNTHETIC"}


@app.get("/api/v1/education/staff-accounts/school")
def list_school_staff_accounts(institution_id: str, actor: Actor = Depends(require("NATIONAL_ADMIN", "BALOCHISTAN_DIRECTORATE", "BALOCHISTAN_DEO")), db: Session = Depends(db_session)):
    institution = db.get(Institution, institution_id)
    if not institution or institution.institution_type != "SCHOOL":
        raise HTTPException(status_code=404, detail="School not found")
    if actor.role in {"BALOCHISTAN_DIRECTORATE", "BALOCHISTAN_DEO"} and institution.province.casefold() != "balochistan":
        raise HTTPException(status_code=403, detail="Balochistan education authority may view accounts only for provincial schools")
    if actor.role == "BALOCHISTAN_DEO":
        district = _balochistan_deo_district(db, actor)
        school_scope = db.get(InstitutionAdministrativeScope, institution.institution_id)
        if not school_scope or school_scope.district != district:
            raise HTTPException(status_code=403, detail="DEO may view accounts only for schools in its assigned district")
    rows = db.scalars(select(StaffAccount).where(StaffAccount.institution_id == institution_id).order_by(StaffAccount.created_at.desc())).all()
    return [{"staff_id": row.staff_id, "actor_id": row.actor_id, "role": row.role,
             "institution_id": row.institution_id, "active": row.active,
             "created_at": row.created_at, "revoked_at": row.revoked_at} for row in rows]


@app.post("/api/v1/education/staff-accounts/school/{staff_id}/revoke")
def revoke_school_staff_account(staff_id: str, actor: Actor = Depends(require("NATIONAL_ADMIN", "BALOCHISTAN_DIRECTORATE", "BALOCHISTAN_DEO")), db: Session = Depends(db_session)):
    row = db.get(StaffAccount, staff_id)
    if not row:
        raise HTTPException(status_code=404, detail="Staff account not found")
    institution = db.get(Institution, row.institution_id)
    if actor.role in {"BALOCHISTAN_DIRECTORATE", "BALOCHISTAN_DEO"} and (not institution or institution.province.casefold() != "balochistan"):
        raise HTTPException(status_code=403, detail="Balochistan education authority may revoke accounts only for provincial schools")
    if actor.role == "BALOCHISTAN_DEO":
        district = _balochistan_deo_district(db, actor)
        school_scope = db.get(InstitutionAdministrativeScope, row.institution_id)
        if not school_scope or school_scope.district != district:
            raise HTTPException(status_code=403, detail="DEO may revoke accounts only for schools in its assigned district")
    if row.active:
        row.active = False
        row.revoked_at = datetime.now(timezone.utc)
        audit(db, actor, "SCHOOL_STAFF_ACCOUNT_REVOKED", "staff_account", row.staff_id,
              {"institution_id": row.institution_id, "actor_id": row.actor_id})
        db.commit()
    return {"staff_id": row.staff_id, "active": row.active, "revoked_at": row.revoked_at}


@app.get("/api/v1/education/directorate/balochistan/schools")
def list_balochistan_directorate_schools(actor: Actor = Depends(require("BALOCHISTAN_DIRECTORATE")), db: Session = Depends(db_session)):
    """List Balochistan government-school institutions and synthetic enrolment totals."""
    schools = db.scalars(select(Institution).where(
        Institution.institution_type == "SCHOOL",
        Institution.province.ilike("balochistan")
    ).order_by(Institution.name).limit(1000)).all()
    result = []
    for school in schools:
        scope = db.get(InstitutionAdministrativeScope, school.institution_id)
        enrolments = db.scalars(select(Enrollment).where(
            Enrollment.institution_id == school.institution_id
        )).all()
        result.append({
            "institution_id": school.institution_id,
            "name": school.name,
            "province": school.province,
            "division": scope.division if scope else "",
            "district": scope.district if scope else "",
            "tehsil": scope.tehsil if scope else "",
            "recognition_status": school.recognition_status,
            "student_count": len({row.student_ref for row in enrolments}),
            "enrolment_count": len(enrolments),
            "active_enrolment_count": sum(1 for row in enrolments if row.status == "ACTIVE"),
            "data_classification": "SYNTHETIC",
        })
    return result


@app.get("/api/v1/education/directorate/balochistan/summary")
def balochistan_directorate_summary(actor: Actor = Depends(require("BALOCHISTAN_DIRECTORATE")), db: Session = Depends(db_session)):
    """Return province-scoped aggregate counts; no individual student data."""
    schools = db.scalars(select(Institution).where(
        Institution.institution_type == "SCHOOL",
        Institution.province.ilike("balochistan")
    )).all()
    school_ids = [row.institution_id for row in schools]
    enrolments = db.scalars(select(Enrollment).where(
        Enrollment.institution_id.in_(school_ids)
    )).all() if school_ids else []
    return {
        "school_count": len(schools),
        "recognized_school_count": sum(1 for row in schools if row.recognition_status == "RECOGNIZED"),
        "student_count": len({row.student_ref for row in enrolments}),
        "enrolment_count": len(enrolments),
        "active_enrolment_count": sum(1 for row in enrolments if row.status == "ACTIVE"),
        "data_classification": "SYNTHETIC",
    }


@app.get("/api/v1/education/school/student-lookup/{student_ref}")
def lookup_school_student_reference(student_ref: str, actor: Actor = Depends(require("SCHOOL_REGISTRAR")), db: Session = Depends(db_session)):
    """Validate a national student reference for transfer without exposing profile or prior-school data."""
    owned_institution(db, actor, {"SCHOOL"})
    if not student_ref.startswith("SYN-STU-") or len(student_ref) > 64:
        raise HTTPException(status_code=404, detail="Student reference not found")
    exists = db.get(Student, student_ref) is not None
    audit(db, actor, "STUDENT_REFERENCE_LOOKUP", "student_reference", student_ref, {"exists": exists})
    db.commit()
    return {"student_ref": student_ref, "exists": exists, "data_classification": "SYNTHETIC"}

@app.get("/api/v1/education/school/students")
def list_school_students(actor: Actor = Depends(require("SCHOOL_REGISTRAR")), db: Session = Depends(db_session)):
    """Return only synthetic students with enrolments at the authenticated school."""
    institution = owned_institution(db, actor, {"SCHOOL"})
    rows = db.execute(select(Student, Enrollment).join(
        Enrollment, Enrollment.student_ref == Student.student_ref
    ).where(Enrollment.institution_id == institution.institution_id)
      .order_by(Student.display_name, Enrollment.start_date.desc())).all()
    result = {}
    for student, enrollment in rows:
        item = result.setdefault(student.student_ref, {
            "student_ref": student.student_ref,
            "display_name": student.display_name,
            "data_classification": "SYNTHETIC",
            "enrolments": [],
        })
        item["enrolments"].append({
            "enrollment_id": enrollment.enrollment_id,
            "program": enrollment.program,
            "level": enrollment.level,
            "start_date": enrollment.start_date,
            "end_date": enrollment.end_date,
            "status": enrollment.status,
        })
    return list(result.values())


@app.get("/api/v1/education/school/enrollments")
def list_school_enrollments(actor: Actor = Depends(require("SCHOOL_REGISTRAR")), db: Session = Depends(db_session)):
    """Return enrolments owned by the authenticated, recognized school only."""
    institution = owned_institution(db, actor, {"SCHOOL"})
    rows = db.execute(select(Enrollment, Student.display_name).join(
        Student, Student.student_ref == Enrollment.student_ref
    ).where(Enrollment.institution_id == institution.institution_id)
      .order_by(Enrollment.start_date.desc()).limit(500)).all()
    return [{
        "enrollment_id": enrollment.enrollment_id,
        "student_ref": enrollment.student_ref,
        "display_name": display_name,
        "program": enrollment.program,
        "level": enrollment.level,
        "start_date": enrollment.start_date,
        "end_date": enrollment.end_date,
        "status": enrollment.status,
        "data_classification": "SYNTHETIC",
    } for enrollment, display_name in rows]


@app.get("/api/v1/education/madrasa/students")
def list_madrasa_students(actor: Actor = Depends(require("MADRASA_REGISTRAR")), db: Session = Depends(db_session)):
    """Return only students registered at the authenticated madrasa."""
    institution = owned_institution(db, actor, {"MADRASA"})
    rows = db.execute(select(Student).join(
        StudentInstitutionLink, StudentInstitutionLink.student_ref == Student.student_ref
    ).where(StudentInstitutionLink.institution_id == institution.institution_id)
     .order_by(Student.display_name).limit(1000)).scalars().all()
    return [{"student_ref": row.student_ref, "display_name": row.display_name,
             "data_classification": "SYNTHETIC"} for row in rows]


@app.get("/api/v1/education/madrasa/enrollments")
def list_madrasa_enrollments(actor: Actor = Depends(require("MADRASA_REGISTRAR")), db: Session = Depends(db_session)):
    """Return only enrolments owned by the authenticated madrasa."""
    institution = owned_institution(db, actor, {"MADRASA"})
    rows = db.execute(select(Enrollment, Student.display_name).join(
        Student, Student.student_ref == Enrollment.student_ref
    ).where(Enrollment.institution_id == institution.institution_id)
     .order_by(Enrollment.start_date.desc()).limit(500)).all()
    return [{"enrollment_id": e.enrollment_id, "student_ref": e.student_ref,
             "display_name": name, "program": e.program, "level": e.level,
             "start_date": e.start_date, "end_date": e.end_date, "status": e.status,
             "data_classification": "SYNTHETIC"} for e, name in rows]


@app.get("/api/v1/education/board/enrollments")
def list_board_enrollments(actor: Actor = Depends(require("BOARD_OFFICER", "MADRASA_BOARD_OFFICER")), db: Session = Depends(db_session)):
    """List only examination enrollments owned by the authenticated board."""
    allowed = {"BISE", "FBISE", "BBTE"} if actor.role == "BOARD_OFFICER" else {"WIFAQ_UL_MADARIS"}
    institution = owned_institution(db, actor, allowed)
    levels = ({"MATRIC", "INTERMEDIATE"} if institution.institution_type in {"BISE", "FBISE"} else {"DAE", "D_COM"} if institution.institution_type == "BBTE" else {"SANVIA_AAMA", "SANVIA_KHASA", "SHAHADAT_UL_ALIA", "SHAHADAT_UL_ALAMIA"})
    rows = db.scalars(select(Enrollment).where(
        Enrollment.institution_id == institution.institution_id,
        Enrollment.level.in_(levels)
    ).order_by(Enrollment.start_date.desc()).limit(500)).all()
    return [{
        "enrollment_id": row.enrollment_id,
        "student_ref": row.student_ref,
        "program": row.program,
        "level": row.level,
        "start_date": row.start_date,
        "end_date": row.end_date,
        "status": row.status,
        "data_classification": "SYNTHETIC",
    } for row in rows]


@app.get("/api/v1/education/board/credentials")
def list_board_credentials(actor: Actor = Depends(require("BOARD_OFFICER", "MADRASA_BOARD_OFFICER")), db: Session = Depends(db_session)):
    """List credentials issued by this board only; never expose student identity details."""
    allowed = {"BISE", "FBISE", "BBTE"} if actor.role == "BOARD_OFFICER" else {"WIFAQ_UL_MADARIS"}
    institution = owned_institution(db, actor, allowed)
    credential_types = ({"MATRIC_CERTIFICATE", "INTERMEDIATE_CERTIFICATE"} if institution.institution_type in {"BISE", "FBISE"} else {"DAE_DIPLOMA", "D_COM_DIPLOMA"} if institution.institution_type == "BBTE" else {"SANVIA_AAMA_CERTIFICATE", "SANVIA_KHASA_CERTIFICATE", "SHAHADAT_UL_ALIA_CERTIFICATE", "SHAHADAT_UL_ALAMIA_CERTIFICATE"})
    rows = db.scalars(select(Credential).where(
        Credential.issuer_institution_id == institution.institution_id,
        Credential.credential_type.in_(credential_types)
    ).order_by(Credential.award_date.desc()).limit(500)).all()
    return [{
        "credential_id": row.credential_id,
        "enrollment_id": row.enrollment_id,
        "credential_type": row.credential_type,
        "credential_number": row.credential_number,
        "title": row.title,
        "award_date": row.award_date,
        "result_summary": row.result_summary,
        "verification_status": row.verification_status,
        "verification_reason": row.verification_reason,
        "data_classification": "SYNTHETIC",
    } for row in rows]

@app.get("/api/v1/education/student/me")
def student_self_service(actor: Actor = Depends(require("STUDENT")), db: Session = Depends(db_session)):
    """Return only the authenticated student's own synthetic academic record."""
    student_ref = actor.student_ref
    if not student_ref or not student_ref.startswith("SYN-STU-"):
        raise HTTPException(status_code=403, detail="Student API key must be bound to a synthetic student reference")
    student = db.get(Student, student_ref)
    if not student:
        raise HTTPException(status_code=404, detail="Student record not found")
    enrollments = db.scalars(
        select(Enrollment).where(Enrollment.student_ref == student_ref)
        .order_by(Enrollment.start_date.desc())
    ).all()
    history = []
    for enrollment in enrollments:
        institution = db.get(Institution, enrollment.institution_id)
        events = db.scalars(
            select(AcademicEvent).where(AcademicEvent.enrollment_id == enrollment.enrollment_id)
            .order_by(AcademicEvent.recorded_at)
        ).all()
        credentials = db.scalars(
            select(Credential).where(Credential.enrollment_id == enrollment.enrollment_id)
            .order_by(Credential.award_date.desc())
        ).all()
        semesters = db.scalars(
            select(UniversitySemester).where(UniversitySemester.enrollment_id == enrollment.enrollment_id)
            .order_by(UniversitySemester.academic_period)
        ).all()
        clearance = db.scalar(
            select(GraduationClearance).where(GraduationClearance.enrollment_id == enrollment.enrollment_id)
            .order_by(GraduationClearance.assessed_at.desc())
        )
        history.append({
            "enrollment_id": enrollment.enrollment_id,
            "institution": institution.name if institution else "Institution",
            "program": enrollment.program,
            "level": enrollment.level,
            "start_date": enrollment.start_date,
            "end_date": enrollment.end_date,
            "status": enrollment.status,
            "events": [{
                "event_id": event.event_id, "event_type": event.event_type,
                "academic_period": event.academic_period, "payload": json.loads(event.payload_json),
                "recorded_at": event.recorded_at,
            } for event in events],
            "semesters": [{
                "semester_id": row.semester_id, "academic_period": row.academic_period,
                "credits_attempted": row.credits_attempted, "credits_earned": row.credits_earned,
                "gpa": row.gpa, "standing": row.standing,
            } for row in semesters],
            "graduation_assessment": ({
                "status": clearance.status, "total_credits_earned": clearance.total_credits_earned,
                "cumulative_gpa": clearance.cumulative_gpa, "assessed_at": clearance.assessed_at,
                "assessment_reason": clearance.assessment_reason,
            } if clearance else None),
            "credentials": [{
                "credential_id": row.credential_id, "credential_type": row.credential_type,
                "title": row.title, "award_date": row.award_date,
                "verification_status": row.verification_status,
            } for row in credentials],
        })
    applications = db.scalars(
        select(IBCCApplication).where(IBCCApplication.student_ref == student_ref)
        .order_by(IBCCApplication.created_at.desc())
    ).all()
    return {
        "student_ref": student.student_ref,
        "display_name": student.display_name,
        "enrolments": history,
        "ibcc_applications": [{
            "application_id": row.application_id, "credential_id": row.credential_id,
            "requested_equivalence": row.requested_equivalence, "purpose": row.purpose,
            "status": row.status, "decision_reason": row.decision_reason,
            "created_at": row.created_at, "decision_at": row.decision_at,
        } for row in applications],
        "data_classification": "SYNTHETIC",
    }


app.mount("/student", StaticFiles(directory=str(Path(__file__).resolve().parent.parent / "student-portal"), html=True), name="student-portal")

app.mount("/school", StaticFiles(directory=str(Path(__file__).resolve().parent.parent / "school-portal"), html=True), name="school-portal")

app.mount("/madrasa", StaticFiles(directory=str(Path(__file__).resolve().parent.parent / "madrasa-portal"), html=True), name="madrasa-portal")

app.mount("/directorate-balochistan", StaticFiles(directory=str(Path(__file__).resolve().parents[3] / "provincial" / "balochistan" / "directorate-portal"), html=True), name="balochistan-directorate-portal")

app.mount("/board", StaticFiles(directory=str(Path(__file__).resolve().parent.parent / "board-portal"), html=True), name="board-portal")

app.mount("/national-education", StaticFiles(directory=str(Path(__file__).resolve().parent.parent / "national-portal"), html=True), name="national-education-portal")
app.mount("/hec", StaticFiles(directory=str(Path(__file__).resolve().parent.parent / "portal"), html=True), name="hec-portal")
app.mount("/university-registrar", StaticFiles(directory=str(Path(__file__).resolve().parent.parent / "university-portal"), html=True), name="university-registrar-portal")
app.mount("/ibcc", StaticFiles(directory=str(Path(__file__).resolve().parent.parent / "ibcc-portal"), html=True), name="ibcc-portal")


# HEC scholarship announcements and province/district quota workflows.
from app.scholarships import router as hec_scholarships_router
app.include_router(hec_scholarships_router)
app.mount("/scholarships", StaticFiles(directory=str(Path(__file__).resolve().parent.parent / "scholarships-portal"), html=True), name="hec-scholarships-portal")
app.mount("/admissions", StaticFiles(directory=str(Path(__file__).resolve().parent.parent / "admissions-portal"), html=True), name="admissions-scholarships-portal")


# National Jobs Portal: employer onboarding, public vacancies, quotas and consent-based
# IBCC/HEC education verification. Provider endpoints are operator-configured X-Road services.
from app.national_jobs import router as national_jobs_router
app.include_router(national_jobs_router)
app.mount("/national-jobs", StaticFiles(directory=str(Path(__file__).resolve().parents[2] / "national-jobs-portal"), html=True), name="national-jobs-portal")
