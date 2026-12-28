"""Agency-local, synthetic-first X-Road provider for law-enforcement metadata.

Deploy one isolated instance per agency with a distinct database, X-Road
subsystem, OIDC audience and consumer allow-list. No person-wide search exists.
"""
from __future__ import annotations

import hashlib
import json
import os
import uuid
from datetime import datetime, timezone
from typing import Any

import jwt
from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import JSONResponse
from jwt import PyJWKClient
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

AGENCY = os.getenv("LAW_ENFORCEMENT_AGENCY", "FIA").upper()
PROFILE = os.getenv("LAW_ENFORCEMENT_PROFILE", "fia").lower()
DATABASE_URL = os.getenv("LAW_ENFORCEMENT_DATABASE_URL", "sqlite:///./law_enforcement_synthetic.db")
OIDC_ISSUER = os.getenv("LAW_ENFORCEMENT_OIDC_ISSUER", "")
OIDC_AUDIENCE = os.getenv("LAW_ENFORCEMENT_OIDC_AUDIENCE", "pakistan-law-enforcement-xroad")
OIDC_JWKS_URL = os.getenv("LAW_ENFORCEMENT_OIDC_JWKS_URL", "")
CLIENT_MAP = json.loads(os.getenv("LAW_ENFORCEMENT_XROAD_CLIENT_AGENCY_MAP") or "{}")
DEMO = os.getenv("LAW_ENFORCEMENT_ALLOW_SYNTHETIC_DEMO", "false").lower() == "true"
DEMO_CONSUMER_AGENCY = os.getenv("LAW_ENFORCEMENT_DEMO_CONSUMER_AGENCY", "NCCIA").upper()
ALLOWED_PURPOSES = {
    "RELATED_INVESTIGATION", "COURT_ORDER_COMPLIANCE",
    "LAWFUL_INTER_AGENCY_ASSISTANCE", "MISSING_PERSONS_INVESTIGATION",
}
PROFILE_TYPES = {
    "fia": {"fia_inquiry", "fia_investigation", "immigration_case_reference"},
    "nccia": {"cybercrime_complaint", "cybercrime_investigation", "digital_evidence_reference", "prosecution_reference"},
    "police": {"fir", "police_investigation", "arrest_status", "warrant_status", "court_disposition"},
}
if PROFILE not in PROFILE_TYPES:
    raise RuntimeError("LAW_ENFORCEMENT_PROFILE must be fia, nccia, or police.")
if not AGENCY or len(AGENCY) > 64:
    raise RuntimeError("LAW_ENFORCEMENT_AGENCY must be a valid agency code.")

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
_jwks = PyJWKClient(OIDC_JWKS_URL, cache_keys=True) if OIDC_JWKS_URL else None


class Base(DeclarativeBase):
    pass


class AgencyRecord(Base):
    __tablename__ = "agency_records"
    record_ref: Mapped[str] = mapped_column(String(100), primary_key=True)
    record_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(64), nullable=False)
    occurred_on: Mapped[str | None] = mapped_column(String(10), nullable=True)
    legal_sections: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    court_disposition: Mapped[str] = mapped_column(String(64), default="NOT_RECORDED", nullable=False)
    classification: Mapped[str] = mapped_column(String(16), default="SYNTHETIC", nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)


class DisclosureGrant(Base):
    __tablename__ = "disclosure_grants"
    grant_id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    record_ref: Mapped[str] = mapped_column(ForeignKey("agency_records.record_ref"), nullable=False, index=True)
    consumer_agency: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    purpose: Mapped[str] = mapped_column(String(64), nullable=False)
    allowed_fields: Mapped[str] = mapped_column(Text, nullable=False)
    approval_ref: Mapped[str] = mapped_column(String(160), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    sequence: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    actor: Mapped[str] = mapped_column(String(160), nullable=False)
    consumer_agency: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    record_ref: Mapped[str] = mapped_column(String(100), nullable=False)
    purpose: Mapped[str] = mapped_column(String(64), nullable=False)
    legal_authority_ref: Mapped[str] = mapped_column(String(160), nullable=False)
    agency_case_ref: Mapped[str] = mapped_column(String(100), nullable=False)
    field_scope: Mapped[str] = mapped_column(Text, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    previous_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    digest: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)


class DisclosureRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    agency_case_ref: str = Field(min_length=3, max_length=100)
    legal_authority_ref: str = Field(min_length=5, max_length=160)
    purpose: str
    requested_fields: list[str] = Field(min_length=1, max_length=8)

    @field_validator("requested_fields")
    @classmethod
    def unique_nonempty_fields(cls, fields: list[str]) -> list[str]:
        if any(not field or field.strip() != field for field in fields):
            raise ValueError("Field names must be non-empty and trimmed.")
        if len(set(fields)) != len(fields):
            raise ValueError("Duplicate requested fields are not allowed.")
        return fields


class SourceGrantRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    record_ref: str = Field(min_length=3, max_length=100)
    consumer_agency: str = Field(min_length=2, max_length=64)
    purpose: str
    allowed_fields: list[str] = Field(min_length=1, max_length=6)
    approval_ref: str = Field(min_length=5, max_length=160)

    @field_validator("allowed_fields")
    @classmethod
    def unique_nonempty_fields(cls, fields: list[str]) -> list[str]:
        if any(not field or field.strip() != field for field in fields):
            raise ValueError("Field names must be non-empty and trimmed.")
        if len(set(fields)) != len(fields):
            raise ValueError("Duplicate allowed fields are not permitted.")
        return fields


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def now() -> datetime:
    return datetime.now(timezone.utc)


def actor_context(authorization: str | None = Header(default=None),
                  x_demo_actor: str | None = Header(default=None)) -> dict[str, Any]:
    if DEMO:
        if x_demo_actor != "synthetic-authorised-officer":
            raise HTTPException(401, "Synthetic demo actor required.")
        return {"sub": x_demo_actor, "agency": DEMO_CONSUMER_AGENCY,
                "roles": ["LAW_ENFORCEMENT_OFFICER"], "session_active": True,
                "appointment_active": True}
    if not (_jwks and OIDC_ISSUER and authorization and authorization.startswith("Bearer ")):
        raise HTTPException(503, "Verified OIDC identity is not configured.")
    try:
        token = authorization[7:]
        key = _jwks.get_signing_key_from_jwt(token).key
        claims = jwt.decode(token, key, algorithms=["RS256"], issuer=OIDC_ISSUER,
                            audience=OIDC_AUDIENCE,
                            options={"require": ["exp", "iat", "sub", "iss", "aud"]})
        if (not isinstance(claims.get("roles"), list)
                or claims.get("session_active") is not True
                or claims.get("appointment_active") is not True
                or not claims.get("agency")):
            raise ValueError("Required officer claims are missing.")
        return claims
    except Exception as exc:
        raise HTTPException(401, "OIDC token validation failed.") from exc


def trusted_xroad_client(
    x_road_client: str = Header(alias="X-Road-Client"),
    x_road_purpose: str = Header(alias="X-Road-Purpose"),
) -> tuple[str, str]:
    # X-Road-Client must be injected by the trusted Security Server ingress.
    # The ingress must strip client-supplied copies; never expose this API directly.
    mapped = CLIENT_MAP.get(x_road_client)
    if not mapped or mapped not in {"FIA", "NCCIA", "ISLAMABAD_POLICE",
                                    "PUNJAB_POLICE", "SINDH_POLICE",
                                    "KP_POLICE", "BALOCHISTAN_POLICE"}:
        raise HTTPException(403, "X-Road consumer is not registered for this service.")
    if x_road_purpose not in ALLOWED_PURPOSES:
        raise HTTPException(403, "X-Road purpose is not authorised.")
    if mapped == AGENCY:
        raise HTTPException(403, "Self-consumption is not permitted.")
    return mapped, x_road_purpose


def append_audit(db: Session, actor: str, consumer: str, record_ref: str,
                 purpose: str, legal_ref: str, case_ref: str, fields: list[str],
                 action: str = "APPROVED_RECORD_DISCLOSURE") -> None:
    previous = db.scalar(select(AuditEvent).order_by(AuditEvent.sequence.desc()).limit(1))
    previous_digest = previous.digest if previous else "GENESIS"
    occurred_at = now()
    event = {
        "event_id": str(uuid.uuid4()), "actor": actor, "consumer_agency": consumer,
        "action": action, "record_ref": record_ref,
        "purpose": purpose, "legal_authority_ref": legal_ref, "agency_case_ref": case_ref,
        "field_scope": sorted(fields), "occurred_at": occurred_at.isoformat(),
        "previous_digest": previous_digest,
    }
    digest = hashlib.sha256(json.dumps(event, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    db.add(AuditEvent(
        event_id=event["event_id"], actor=actor, consumer_agency=consumer,
        action=event["action"], record_ref=record_ref, purpose=purpose,
        legal_authority_ref=legal_ref, agency_case_ref=case_ref, field_scope=json.dumps(event["field_scope"]),
        occurred_at=occurred_at, previous_digest=previous_digest, digest=digest,
    ))
    db.flush()


def seed_synthetic(db: Session) -> None:
    if not DEMO or db.get(AgencyRecord, f"{AGENCY}-SYN-0001"):
        return
    record_type = {
        "fia": "fia_inquiry", "nccia": "cybercrime_complaint", "police": "fir"
    }[PROFILE]
    record_ref = f"{AGENCY}-SYN-0001"
    db.add(AgencyRecord(record_ref=record_ref, record_type=record_type,
                        status="UNDER_REVIEW", occurred_on="2025-01-15",
                        legal_sections=json.dumps(["SYNTHETIC-SECTION"]),
                        classification="SYNTHETIC"))
    consumer = DEMO_CONSUMER_AGENCY
    if consumer == AGENCY:
        raise RuntimeError("Synthetic demo consumer must be different from the provider agency.")
    db.add(DisclosureGrant(record_ref=record_ref, consumer_agency=consumer,
                           purpose="RELATED_INVESTIGATION",
                           allowed_fields=json.dumps(["record_ref", "record_type", "status",
                                                       "occurred_on", "legal_sections",
                                                       "court_disposition"]),
                           approval_ref="SYNTHETIC-DEMO-APPROVAL", active=True))
    db.commit()


app = FastAPI(
    title=f"{AGENCY} Agency Services — X-Road Provider",
    version="1.0.0",
    description=("Agency-owned, synthetic-first provider. Records remain in the agency database. "
                 "Exact-reference disclosure only; no person search, bulk export or live government connection."),
)


@app.on_event("startup")
def startup() -> None:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_synthetic(db)


@app.get("/health")
def health():
    return {"status": "ok", "agency": AGENCY, "profile": PROFILE,
            "data_classification": "SYNTHETIC" if DEMO else "UNSPECIFIED"}


@app.get("/health/ready")
def readiness(db: Session = Depends(get_db)):
    try:
        db.execute(select(AgencyRecord.record_ref).limit(1))
    except Exception as exc:
        raise HTTPException(503, "Agency database unavailable.") from exc
    return {"status": "ready", "agency": AGENCY}


@app.get("/xroad/openapi.json", include_in_schema=False)
def xroad_openapi():
    # Publish only the explicitly intended data-service operation to X-Road.
    spec = app.openapi()
    spec["paths"] = {path: value for path, value in spec["paths"].items()
                     if path.startswith("/api/v1/records/")}
    return JSONResponse(content=spec)


@app.post("/api/v1/records/{record_ref}/disclosure", tags=["X-Road data services"])
def disclose_exact_record(
    record_ref: str,
    request: DisclosureRequest,
    peer: tuple[str, str] = Depends(trusted_xroad_client),
    actor: dict = Depends(actor_context),
    db: Session = Depends(get_db),
):
    consumer, transport_purpose = peer
    if actor.get("agency") != consumer or "LAW_ENFORCEMENT_OFFICER" not in actor.get("roles", []):
        raise HTTPException(403, "Authenticated officer and X-Road consumer agency do not match.")
    if request.purpose != transport_purpose:
        raise HTTPException(403, "Request purpose does not match the trusted X-Road purpose.")
    if request.purpose not in ALLOWED_PURPOSES:
        raise HTTPException(403, "Purpose is not authorised.")
    record = db.get(AgencyRecord, record_ref)
    if record is None or record.classification != "SYNTHETIC":
        # This increment intentionally contains synthetic records only.
        raise HTTPException(404, "Record not found or not disclosable.")
    grant = db.scalar(select(DisclosureGrant).where(
        DisclosureGrant.record_ref == record_ref,
        DisclosureGrant.consumer_agency == consumer,
        DisclosureGrant.purpose == request.purpose,
        DisclosureGrant.active.is_(True),
    ))
    if grant is None:
        raise HTTPException(403, "Source-agency disclosure grant not found.")
    allowed = set(json.loads(grant.allowed_fields))
    requested = set(request.requested_fields)
    if not requested or not requested <= allowed:
        raise HTTPException(422, "Requested fields exceed the source-approved disclosure scope.")
    values = {
        "record_ref": record.record_ref,
        "record_type": record.record_type,
        "status": record.status,
        "occurred_on": record.occurred_on,
        "legal_sections": json.loads(record.legal_sections),
        "court_disposition": record.court_disposition,
    }
    append_audit(db, actor["sub"], consumer, record_ref, request.purpose,
                 request.legal_authority_ref, request.agency_case_ref, sorted(requested))
    db.commit()
    return {
        "agency": AGENCY,
        "consumer_agency": consumer,
        "record": {key: values[key] for key in sorted(requested)},
        "approval_reference": grant.approval_ref,
        "legal_disclaimer": "AN_ALLEGATION_OR_FIR_IS_NOT_PROOF_OF_GUILT",
        "data_classification": "SYNTHETIC",
    }


def require_source_grant_admin(actor: dict[str, Any]) -> str:
    # Grant administration is deliberately unavailable in synthetic-demo mode:
    # only an agency-issued OIDC identity can exercise this control plane.
    if DEMO:
        raise HTTPException(403, "Source-grant administration is disabled in synthetic demo mode.")
    roles = actor.get("roles", [])
    if actor.get("agency") != AGENCY or "SOURCE_GRANT_ADMIN" not in roles:
        raise HTTPException(403, "An authorised source-agency grant administrator is required.")
    return str(actor["sub"])


@app.post("/api/v1/admin/disclosure-grants", status_code=201,
          tags=["Agency administration"])
def create_source_grant(
    request: SourceGrantRequest,
    actor: dict = Depends(actor_context),
    db: Session = Depends(get_db),
):
    administrator = require_source_grant_admin(actor)
    eligible_consumers = {
        "FIA", "NCCIA", "ISLAMABAD_POLICE", "PUNJAB_POLICE",
        "SINDH_POLICE", "KP_POLICE", "BALOCHISTAN_POLICE",
    }
    if request.consumer_agency not in eligible_consumers or request.consumer_agency == AGENCY:
        raise HTTPException(422, "Consumer agency is not an eligible external agency.")
    if request.purpose not in ALLOWED_PURPOSES:
        raise HTTPException(422, "Purpose is not in the approved purpose vocabulary.")
    record = db.get(AgencyRecord, request.record_ref)
    if record is None or record.classification != "SYNTHETIC":
        raise HTTPException(404, "Grant target not found or not eligible in this development build.")
    supported_fields = {
        "record_ref", "record_type", "status", "occurred_on",
        "legal_sections", "court_disposition",
    }
    fields = set(request.allowed_fields)
    if not fields or not fields <= supported_fields:
        raise HTTPException(422, "Grant fields exceed the provider's approved field catalogue.")
    duplicate = db.scalar(select(DisclosureGrant).where(
        DisclosureGrant.record_ref == request.record_ref,
        DisclosureGrant.consumer_agency == request.consumer_agency,
        DisclosureGrant.purpose == request.purpose,
        DisclosureGrant.active.is_(True),
    ))
    if duplicate:
        raise HTTPException(409, "An active grant already exists for this record, consumer and purpose.")
    grant = DisclosureGrant(
        record_ref=request.record_ref,
        consumer_agency=request.consumer_agency,
        purpose=request.purpose,
        allowed_fields=json.dumps(sorted(fields)),
        approval_ref=request.approval_ref,
        active=True,
    )
    db.add(grant)
    append_audit(
        db, administrator, request.consumer_agency, request.record_ref,
        request.purpose, request.approval_ref, "SOURCE_GRANT_ADMIN",
        sorted(fields), action="SOURCE_DISCLOSURE_GRANT_CREATED",
    )
    db.commit()
    db.refresh(grant)
    return {
        "grant_id": grant.grant_id,
        "record_ref": grant.record_ref,
        "consumer_agency": grant.consumer_agency,
        "purpose": grant.purpose,
        "allowed_fields": sorted(fields),
        "active": grant.active,
        "approval_reference": grant.approval_ref,
    }


@app.delete("/api/v1/admin/disclosure-grants/{grant_id}", tags=["Agency administration"])
def revoke_source_grant(
    grant_id: str,
    actor: dict = Depends(actor_context),
    db: Session = Depends(get_db),
):
    administrator = require_source_grant_admin(actor)
    grant = db.get(DisclosureGrant, grant_id)
    if grant is None:
        raise HTTPException(404, "Disclosure grant not found.")
    if not grant.active:
        raise HTTPException(409, "Disclosure grant is already inactive.")
    grant.active = False
    append_audit(
        db, administrator, grant.consumer_agency, grant.record_ref,
        grant.purpose, grant.approval_ref, "SOURCE_GRANT_ADMIN",
        json.loads(grant.allowed_fields), action="SOURCE_DISCLOSURE_GRANT_REVOKED",
    )
    db.commit()
    return {"grant_id": grant.grant_id, "active": False, "revoked_by": administrator}


@app.get("/api/v1/services", tags=["X-Road metadata"])
def list_services():
    return {"agency": AGENCY, "profile": PROFILE, "services": [
        {"code": f"{AGENCY.lower()}-record-disclosure-v1",
         "method": "POST", "path": "/api/v1/records/{record_ref}/disclosure",
         "description": "Disclose only exact-reference records within source-approved field scope."}
    ]}


# Keep import-time startup safe for ASGI test clients.
