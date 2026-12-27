"""Synthetic-only federated education records demonstrator.

Institutions remain authoritative for source records. HEC and IBCC verify only
credentials in their respective remit. No CNIC or real student data is accepted.
"""
from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

DATABASE_URL = os.getenv("EDUCATION_DATABASE_URL", "sqlite:///./education_synthetic.db")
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


class Student(Base):
    __tablename__ = "education_students"
    student_ref: Mapped[str] = mapped_column(String(64), primary_key=True)
    identity_subject_ref: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(160))
    date_of_birth: Mapped[str] = mapped_column(String(10), default="")
    data_classification: Mapped[str] = mapped_column(String(16), default="SYNTHETIC")


class Enrollment(Base):
    __tablename__ = "education_enrollments"
    enrollment_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    student_ref: Mapped[str] = mapped_column(ForeignKey("education_students.student_ref"), index=True)
    institution_id: Mapped[str] = mapped_column(ForeignKey("education_institutions.institution_id"), index=True)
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
    def __init__(self, actor_id: str, role: str, institution_id: str | None, student_ref: str | None = None):
        self.actor_id, self.role, self.institution_id, self.student_ref = actor_id, role, institution_id, student_ref


def db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def actor_from_header(authorization: str | None = Header(default=None)) -> Actor:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Bearer API key required")
    token = authorization[7:].strip()
    try:
        configured = json.loads(os.getenv("EDUCATION_API_KEYS", "{}"))
    except json.JSONDecodeError:
        raise HTTPException(status_code=503, detail="EDUCATION_API_KEYS is invalid JSON")
    entry = configured.get(token)
    roles = {"NATIONAL_ADMIN", "SCHOOL_REGISTRAR", "BOARD_OFFICER", "IBCC_OFFICER", "UNIVERSITY_REGISTRAR", "HEC_OFFICER", "STUDENT"}
    if not isinstance(entry, dict) or not entry.get("actor_id") or entry.get("role") not in roles:
        raise HTTPException(status_code=403, detail="Invalid or unauthorized API key")
    return Actor(entry["actor_id"], entry["role"], entry.get("institution_id"), entry.get("student_ref"))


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


class StudentIn(BaseModel):
    student_ref: str
    identity_subject_ref: str
    display_name: str = Field(min_length=1, max_length=160)
    date_of_birth: str = ""


class EnrollmentIn(BaseModel):
    student_ref: str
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


class IBCCApplicationIn(BaseModel):
    credential_id: str
    requested_equivalence: str = Field(min_length=2, max_length=80)
    purpose: str = Field(default="", max_length=200)


class IBCCDecisionIn(BaseModel):
    decision: str
    reason: str = Field(min_length=5, max_length=500)


app = FastAPI(title="Pakistan National Education Records — Synthetic Demonstrator", version="0.1.0")


@app.on_event("startup")
def startup():
    # Demo only; production must use reviewed Alembic migrations.
    Base.metadata.create_all(bind=engine)


@app.get("/health")
def health():
    return {"status": "ok", "data_classification": "SYNTHETIC"}


@app.post("/api/v1/education/institutions", status_code=201)
def register_institution(payload: InstitutionIn, actor: Actor = Depends(require("NATIONAL_ADMIN")), db: Session = Depends(db_session)):
    if payload.institution_type not in {"SCHOOL", "BISE", "IBCC", "UNIVERSITY", "HEC"}:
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


@app.post("/api/v1/education/students", status_code=201)
def register_student(payload: StudentIn, actor: Actor = Depends(require("SCHOOL_REGISTRAR", "UNIVERSITY_REGISTRAR")), db: Session = Depends(db_session)):
    institution = owned_institution(db, actor, {"SCHOOL", "UNIVERSITY"})
    ensure_synthetic(payload.student_ref, payload.identity_subject_ref)
    if db.get(Student, payload.student_ref) or db.scalar(select(Student).where(Student.identity_subject_ref == payload.identity_subject_ref)):
        raise HTTPException(status_code=409, detail="Student reference already registered")
    row = Student(**payload.model_dump(), data_classification="SYNTHETIC")
    db.add(row)
    audit(db, actor, "STUDENT_REGISTERED", "student", row.student_ref, {"institution_id": institution.institution_id})
    db.commit()
    return {"student_ref": row.student_ref, "data_classification": row.data_classification}


@app.post("/api/v1/education/enrollments", status_code=201)
def create_enrollment(payload: EnrollmentIn, actor: Actor = Depends(require("SCHOOL_REGISTRAR", "BOARD_OFFICER", "UNIVERSITY_REGISTRAR")), db: Session = Depends(db_session)):
    allowed_institutions = {"SCHOOL"} if actor.role == "SCHOOL_REGISTRAR" else {"BISE"} if actor.role == "BOARD_OFFICER" else {"UNIVERSITY"}
    institution = owned_institution(db, actor, allowed_institutions)
    if not db.get(Student, payload.student_ref):
        raise HTTPException(status_code=404, detail="Student not found")
    allowed_levels = ({"PRIMARY", "MIDDLE", "MATRIC", "INTERMEDIATE"} if institution.institution_type == "SCHOOL" else {"MATRIC", "INTERMEDIATE"} if institution.institution_type == "BISE" else {"UNDERGRADUATE", "POSTGRADUATE", "DOCTORAL"})
    if payload.level not in allowed_levels:
        raise HTTPException(status_code=422, detail="Education level is not valid for this institution type")
    row = Enrollment(enrollment_id=str(uuid.uuid4()), student_ref=payload.student_ref, institution_id=institution.institution_id,
                     program=payload.program, level=payload.level, start_date=payload.start_date, end_date=payload.end_date)
    db.add(row)
    audit(db, actor, "ENROLLMENT_CREATED", "enrollment", row.enrollment_id, {"student_ref": row.student_ref})
    db.commit()
    return {"enrollment_id": row.enrollment_id, "student_ref": row.student_ref, "institution_id": row.institution_id, "status": row.status}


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


@app.post("/api/v1/education/credentials", status_code=201)
def issue_credential(payload: CredentialIn, actor: Actor = Depends(require("BOARD_OFFICER", "UNIVERSITY_REGISTRAR")), db: Session = Depends(db_session)):
    allowed = {"BISE"} if actor.role == "BOARD_OFFICER" else {"UNIVERSITY"}
    institution = owned_institution(db, actor, allowed)
    enrollment = db.get(Enrollment, payload.enrollment_id)
    if not enrollment:
        raise HTTPException(status_code=404, detail="Enrollment not found")
    if actor.role == "BOARD_OFFICER":
        if enrollment.institution_id != institution.institution_id or enrollment.level not in {"MATRIC", "INTERMEDIATE"} or payload.credential_type not in {"MATRIC_CERTIFICATE", "INTERMEDIATE_CERTIFICATE"}:
            raise HTTPException(status_code=403, detail="Boards may issue Matric/Intermediate credentials only for eligible school records")
        if payload.credential_type == "MATRIC_CERTIFICATE" and enrollment.level != "MATRIC":
            raise HTTPException(status_code=422, detail="Matric credential requires a Matric enrollment")
        if payload.credential_type == "INTERMEDIATE_CERTIFICATE" and enrollment.level != "INTERMEDIATE":
            raise HTTPException(status_code=422, detail="Intermediate credential requires an Intermediate enrollment")
    elif enrollment.institution_id != institution.institution_id or payload.credential_type not in {"TRANSCRIPT", "DEGREE", "DIPLOMA"}:
        raise HTTPException(status_code=403, detail="University may issue credentials only for its own enrollments")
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
def verify_credential(credential_id: str, payload: VerificationIn, actor: Actor = Depends(require("IBCC_OFFICER", "HEC_OFFICER")), db: Session = Depends(db_session)):
    credential = db.get(Credential, credential_id)
    if not credential:
        raise HTTPException(status_code=404, detail="Credential not found")
    issuer = db.get(Institution, credential.issuer_institution_id)
    expected_role = "IBCC_OFFICER" if issuer and issuer.institution_type == "BISE" else "HEC_OFFICER" if issuer and issuer.institution_type == "UNIVERSITY" else None
    if actor.role != expected_role:
        raise HTTPException(status_code=403, detail="Credential is outside this authority's verification remit")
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


@app.get("/api/v1/education/students/{student_ref}/history")
def student_history(student_ref: str, actor: Actor = Depends(require("NATIONAL_ADMIN", "SCHOOL_REGISTRAR", "BOARD_OFFICER", "IBCC_OFFICER", "UNIVERSITY_REGISTRAR", "HEC_OFFICER")), db: Session = Depends(db_session)):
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
def public_verification(credential_id: str, db: Session = Depends(db_session)):
    credential = db.get(Credential, credential_id)
    if not credential:
        raise HTTPException(status_code=404, detail="Credential not found")
    issuer = db.get(Institution, credential.issuer_institution_id)
    return {"credential_id": credential.credential_id, "credential_type": credential.credential_type,
            "title": credential.title, "issuer": issuer.name if issuer else "Unknown",
            "award_date": credential.award_date, "verification_status": credential.verification_status,
            "data_classification": "SYNTHETIC"}


@app.post("/api/v1/education/ibcc/applications", status_code=201)
def submit_ibcc_application(payload: IBCCApplicationIn, actor: Actor = Depends(require("STUDENT")), db: Session = Depends(db_session)):
    if not actor.student_ref or not actor.student_ref.startswith("SYN-STU-"):
        raise HTTPException(status_code=403, detail="Student API key must be bound to a synthetic student reference")
    credential = db.get(Credential, payload.credential_id)
    if not credential or credential.student_ref != actor.student_ref:
        raise HTTPException(status_code=404, detail="Credential not found for this student")
    issuer = db.get(Institution, credential.issuer_institution_id)
    if not issuer or issuer.institution_type != "BISE" or credential.credential_type not in {"MATRIC_CERTIFICATE", "INTERMEDIATE_CERTIFICATE"}:
        raise HTTPException(status_code=422, detail="IBCC equivalence applications require a Matric or Intermediate board credential")
    if credential.verification_status != "VERIFIED":
        raise HTTPException(status_code=409, detail="Board credential must be verified before equivalence application")
    existing = db.scalar(select(IBCCApplication).where(IBCCApplication.credential_id == payload.credential_id, IBCCApplication.status == "PENDING"))
    if existing:
        raise HTTPException(status_code=409, detail="A pending application already exists for this credential")
    row = IBCCApplication(application_id=str(uuid.uuid4()), student_ref=actor.student_ref, credential_id=credential.credential_id,
                          requested_equivalence=payload.requested_equivalence, purpose=payload.purpose, status="PENDING")
    db.add(row)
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
             "purpose": row.purpose, "status": row.status, "decision_reason": row.decision_reason,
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
