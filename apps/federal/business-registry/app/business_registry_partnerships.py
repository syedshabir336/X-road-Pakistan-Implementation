"""Balochistan Partnership Act sections 58-59 workflow.

Synthetic workflow orchestration only. The platform records, but never makes,
the statutory Registrar's registration decision. Evidence references are
metadata only; binary uploads and real identity documents are out of scope.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from pathlib import Path
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import DateTime, ForeignKey, Index, JSON, String, Text, select
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session


def utcnow():
    return datetime.now(timezone.utc)


class PartnershipBase(DeclarativeBase):
    pass


class PartnershipApplication(PartnershipBase):
    __tablename__ = "business_registry_partnership_applications"
    __table_args__ = (
        Index("ix_br_partnership_applicant_status", "applicant_reference", "status"),
        Index("ix_br_partnership_jurisdiction_status", "jurisdiction", "status"),
    )
    application_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    jurisdiction: Mapped[str] = mapped_column(String(32), nullable=False, default="BALOCHISTAN")
    applicant_reference: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    firm_name: Mapped[str] = mapped_column(String(200), nullable=False)
    principal_place_of_business: Mapped[str] = mapped_column(String(500), nullable=False)
    other_places_of_business: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    partners: Mapped[list] = mapped_column(JSON, nullable=False)
    firm_duration: Mapped[str] = mapped_column(String(200), nullable=False)
    signature_mode: Mapped[str] = mapped_column(String(16), nullable=False)
    authorised_agents: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    prescribed_verification: Mapped[dict] = mapped_column(JSON, nullable=False)
    evidence: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    applicant_declaration: Mapped[dict] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="DRAFT", index=True)
    registrar_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    official_registration_number: Mapped[str | None] = mapped_column(String(100), nullable=True, unique=True)
    decision_actor: Mapped[str | None] = mapped_column(String(120), nullable=True)
    decision_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class PartnershipWorkflowEvent(PartnershipBase):
    __tablename__ = "business_registry_partnership_workflow_events"
    __table_args__ = (Index("ix_br_partnership_events_application_time", "application_id", "occurred_at"),)
    event_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    application_id: Mapped[str] = mapped_column(ForeignKey("business_registry_partnership_applications.application_id"), nullable=False)
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    previous_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    new_status: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(120), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class PartnerInput(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    address: str = Field(min_length=5, max_length=500)
    joined_on: date
    synthetic_identity_reference: str | None = Field(default=None, min_length=3, max_length=80,
        description="Synthetic reference only. Never submit a real CNIC or identity number.")
    signature_attested: bool = False


class EvidenceReference(BaseModel):
    category: Literal["PARTNERSHIP_DEED", "PARTNER_AUTHORITY", "IDENTITY_ATTESTATION", "OTHER"]
    file_name: str = Field(min_length=1, max_length=180)
    media_type: str = Field(min_length=3, max_length=100)
    sha256: str = Field(pattern=r"^[a-fA-F0-9]{64}$")
    storage_reference: str = Field(min_length=3, max_length=240)


class PartnershipApplicationCreate(BaseModel):
    jurisdiction: Literal["BALOCHISTAN"] = "BALOCHISTAN"
    firm_name: str = Field(min_length=3, max_length=200)
    principal_place_of_business: str = Field(min_length=5, max_length=500)
    other_places_of_business: list[str] = Field(default_factory=list, max_length=30)
    partners: list[PartnerInput] = Field(min_length=2, max_length=100)
    firm_duration: str = Field(min_length=2, max_length=200,
        description="For example, at-will or a stated term; use the deed's wording.")
    signature_mode: Literal["PARTNERS", "AUTHORISED_AGENTS"]
    authorised_agents: list[dict] = Field(default_factory=list, max_length=100)
    prescribed_verification: dict = Field(description="Structured verification declaration; no identity-document images.")
    evidence: list[EvidenceReference] = Field(default_factory=list, max_length=30)
    applicant_declaration: dict

    @model_validator(mode="after")
    def validate_signatures_and_declaration(self):
        if self.signature_mode == "PARTNERS":
            if any(not partner.signature_attested for partner in self.partners):
                raise ValueError("Every partner must attest their signature in PARTNERS mode.")
            if self.authorised_agents:
                raise ValueError("Authorised agents must be empty in PARTNERS mode.")
        else:
            if len(self.authorised_agents) < 1:
                raise ValueError("At least one authorised agent is required in AUTHORISED_AGENTS mode.")
            if any(not isinstance(agent, dict) or not agent.get("full_name") or not agent.get("authority_reference")
                   for agent in self.authorised_agents):
                raise ValueError("Each agent requires full_name and authority_reference.")
        if self.applicant_declaration.get("accepted") is not True:
            raise ValueError("Applicant declaration must be affirmatively accepted.")
        if not self.applicant_declaration.get("version"):
            raise ValueError("Applicant declaration version is required.")
        if not isinstance(self.prescribed_verification, dict) or self.prescribed_verification.get("verified") is not True:
            raise ValueError("Prescribed verification must be affirmatively attested.")
        return self


class PartnershipCorrectionRequest(BaseModel):
    note: str = Field(min_length=5, max_length=2000)


class PartnershipRegistrarDecision(BaseModel):
    decision: Literal["REGISTER", "REJECT"]
    registrar_note: str = Field(min_length=5, max_length=2000)
    official_registration_number: str | None = Field(default=None, min_length=1, max_length=100)

    @model_validator(mode="after")
    def require_official_number_for_registration(self):
        if self.decision == "REGISTER" and not self.official_registration_number:
            raise ValueError("The Registrar must supply the official registration number.")
        if self.decision == "REJECT" and self.official_registration_number is not None:
            raise ValueError("A rejected application cannot carry a registration number.")
        return self


class PartnershipApplicationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    application_id: str
    jurisdiction: str
    applicant_reference: str
    firm_name: str
    principal_place_of_business: str
    other_places_of_business: list
    partners: list
    firm_duration: str
    signature_mode: str
    authorised_agents: list
    prescribed_verification: dict
    evidence: list
    applicant_declaration: dict
    status: str
    registrar_note: str | None
    official_registration_number: str | None
    decision_actor: str | None
    decision_at: datetime | None
    created_at: datetime
    updated_at: datetime


class PartnershipWorkflowEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    event_id: str
    application_id: str
    event_type: str
    previous_status: str | None
    new_status: str
    actor_id: str
    note: str | None
    occurred_at: datetime


def create_partnership_router(get_db, require_business_applicant, require_registrar_key):
    router = APIRouter(prefix="/api/v1/business-registry/balochistan/partnership-applications",
                       tags=["Balochistan partnership registration"])

    def applicant_id(actor):
        # The shared demo mode is explicitly synthetic and loopback-only.
        return actor.get("applicant_reference") or ("SYNTHETIC-DEMO-APPLICANT" if actor.get("demo") else None)

    def applicant_can_read(actor, record):
        if applicant_id(actor) != record.applicant_reference:
            raise HTTPException(status_code=404, detail="Partnership application not found.")

    def require_balochistan_registrar(actor, write=True):
        permitted = {"REGISTRAR", "SUPERVISOR"} if write else {"REGISTRAR", "SUPERVISOR", "AUDITOR"}
        if not permitted.intersection(actor.get("roles", [])):
            raise HTTPException(status_code=403, detail="Registrar role does not permit this operation.")
        if actor.get("authority") != "PROVINCIAL_REGISTRAR" or actor.get("province") != "BALOCHISTAN":
            raise HTTPException(status_code=403, detail="Only the Balochistan Registrar's authority scope may access this queue.")
        return actor

    def record_event(db, record, event_type, previous, actor_id, note=None):
        db.add(PartnershipWorkflowEvent(event_id=str(uuid4()), application_id=record.application_id,
            event_type=event_type, previous_status=previous, new_status=record.status,
            actor_id=actor_id, note=note))

    @router.post("", response_model=PartnershipApplicationOut, status_code=status.HTTP_201_CREATED)
    def create_application(payload: PartnershipApplicationCreate,
                           actor: dict = Depends(require_business_applicant), db: Session = Depends(get_db)):
        owner = applicant_id(actor)
        if not owner:
            raise HTTPException(status_code=503, detail="A persistent applicant identity is required.")
        record = PartnershipApplication(application_id=str(uuid4()), applicant_reference=owner,
            firm_name=payload.firm_name.strip(), principal_place_of_business=payload.principal_place_of_business,
            other_places_of_business=payload.other_places_of_business,
            partners=[p.model_dump(mode="json") for p in payload.partners], firm_duration=payload.firm_duration,
            signature_mode=payload.signature_mode, authorised_agents=payload.authorised_agents,
            prescribed_verification=payload.prescribed_verification,
            evidence=[e.model_dump() for e in payload.evidence],
            applicant_declaration=payload.applicant_declaration, status="DRAFT")
        db.add(record)
        record_event(db, record, "DRAFT_CREATED", None, owner)
        db.commit()
        db.refresh(record)
        return record

    @router.get("/mine", response_model=list[PartnershipApplicationOut])
    def list_my_applications(actor: dict = Depends(require_business_applicant), db: Session = Depends(get_db)):
        owner = applicant_id(actor)
        if not owner:
            raise HTTPException(status_code=503, detail="A persistent applicant identity is required.")
        return db.scalars(select(PartnershipApplication).where(
            PartnershipApplication.applicant_reference == owner
        ).order_by(PartnershipApplication.created_at.desc()).limit(100)).all()

    @router.get("/mine/{application_id}", response_model=PartnershipApplicationOut)
    def get_my_application(application_id: str, actor: dict = Depends(require_business_applicant),
                           db: Session = Depends(get_db)):
        owner = applicant_id(actor)
        record = db.get(PartnershipApplication, application_id)
        if record is None or record.applicant_reference != owner:
            raise HTTPException(status_code=404, detail="Partnership application not found.")
        return record

    @router.put("/mine/{application_id}", response_model=PartnershipApplicationOut)
    def update_my_application(application_id: str, payload: PartnershipApplicationCreate,
                              actor: dict = Depends(require_business_applicant), db: Session = Depends(get_db)):
        owner = applicant_id(actor)
        record = db.get(PartnershipApplication, application_id)
        if record is None or record.applicant_reference != owner:
            raise HTTPException(status_code=404, detail="Partnership application not found.")
        if record.status not in {"DRAFT", "CORRECTION_REQUESTED"}:
            raise HTTPException(status_code=409, detail="Only drafts or correction-requested applications may be edited.")
        previous = record.status
        record.firm_name = payload.firm_name.strip()
        record.principal_place_of_business = payload.principal_place_of_business
        record.other_places_of_business = payload.other_places_of_business
        record.partners = [p.model_dump(mode="json") for p in payload.partners]
        record.firm_duration = payload.firm_duration
        record.signature_mode = payload.signature_mode
        record.authorised_agents = payload.authorised_agents
        record.prescribed_verification = payload.prescribed_verification
        record.evidence = [e.model_dump() for e in payload.evidence]
        record.applicant_declaration = payload.applicant_declaration
        record.status = "DRAFT"
        record.registrar_note = None
        record_event(db, record, "APPLICANT_CORRECTION_SUBMITTED", previous, owner)
        db.commit()
        db.refresh(record)
        return record

    @router.post("/{application_id}/submit", response_model=PartnershipApplicationOut)
    def submit_application(application_id: str, actor: dict = Depends(require_business_applicant),
                           db: Session = Depends(get_db)):
        record = db.get(PartnershipApplication, application_id)
        if record is None:
            raise HTTPException(status_code=404, detail="Partnership application not found.")
        applicant_can_read(actor, record)
        if record.status not in {"DRAFT", "CORRECTION_REQUESTED"}:
            raise HTTPException(status_code=409, detail="Only a draft or correction-requested application can be submitted.")
        if len(record.partners) < 2:
            raise HTTPException(status_code=422, detail="At least two partners are required.")
        if record.signature_mode == "PARTNERS" and any(not p.get("signature_attested") for p in record.partners):
            raise HTTPException(status_code=422, detail="All partners must attest signatures before submission.")
        previous = record.status
        record.status = "SUBMITTED"
        record.registrar_note = None
        record_event(db, record, "APPLICATION_SUBMITTED", previous, applicant_id(actor))
        db.commit()
        db.refresh(record)
        return record

    @router.get("/registrar/queue", response_model=list[PartnershipApplicationOut])
    def registrar_queue(status_filter: str = Query(default="SUBMITTED", alias="status"),
                        actor: dict = Depends(require_registrar_key), db: Session = Depends(get_db)):
        require_balochistan_registrar(actor, write=False)
        allowed = {"SUBMITTED", "UNDER_REVIEW", "CORRECTION_REQUESTED"}
        if status_filter not in allowed:
            raise HTTPException(status_code=422, detail="Unsupported queue status.")
        return db.scalars(select(PartnershipApplication).where(
            PartnershipApplication.jurisdiction == "BALOCHISTAN",
            PartnershipApplication.status == status_filter
        ).order_by(PartnershipApplication.created_at).limit(100)).all()

    @router.get("/registrar/{application_id}/events", response_model=list[PartnershipWorkflowEventOut])
    def registrar_application_events(application_id: str,
                                     actor: dict = Depends(require_registrar_key),
                                     db: Session = Depends(get_db)):
        require_balochistan_registrar(actor, write=False)
        record = db.get(PartnershipApplication, application_id)
        if record is None or record.jurisdiction != "BALOCHISTAN":
            raise HTTPException(status_code=404, detail="Partnership application not found.")
        return db.scalars(select(PartnershipWorkflowEvent).where(
            PartnershipWorkflowEvent.application_id == application_id
        ).order_by(PartnershipWorkflowEvent.occurred_at, PartnershipWorkflowEvent.event_id)).all()

    @router.post("/{application_id}/review", response_model=PartnershipApplicationOut)
    def start_review(application_id: str, actor: dict = Depends(require_registrar_key),
                     db: Session = Depends(get_db)):
        registrar = require_balochistan_registrar(actor)
        record = db.get(PartnershipApplication, application_id)
        if record is None or record.jurisdiction != "BALOCHISTAN":
            raise HTTPException(status_code=404, detail="Partnership application not found.")
        if record.status != "SUBMITTED":
            raise HTTPException(status_code=409, detail="Only submitted applications can enter review.")
        previous = record.status
        record.status = "UNDER_REVIEW"
        record_event(db, record, "REVIEW_STARTED", previous, registrar["registrar_id"])
        db.commit()
        db.refresh(record)
        return record

    @router.post("/{application_id}/corrections", response_model=PartnershipApplicationOut)
    def request_corrections(application_id: str, payload: PartnershipCorrectionRequest,
                             actor: dict = Depends(require_registrar_key), db: Session = Depends(get_db)):
        registrar = require_balochistan_registrar(actor)
        record = db.get(PartnershipApplication, application_id)
        if record is None or record.jurisdiction != "BALOCHISTAN":
            raise HTTPException(status_code=404, detail="Partnership application not found.")
        if record.status not in {"SUBMITTED", "UNDER_REVIEW"}:
            raise HTTPException(status_code=409, detail="Corrections can only be requested before a final decision.")
        previous = record.status
        record.status = "CORRECTION_REQUESTED"
        record.registrar_note = payload.note
        record_event(db, record, "CORRECTIONS_REQUESTED", previous, registrar["registrar_id"], payload.note)
        db.commit()
        db.refresh(record)
        return record

    @router.post("/{application_id}/decision", response_model=PartnershipApplicationOut)
    def decide_application(application_id: str, payload: PartnershipRegistrarDecision,
                           actor: dict = Depends(require_registrar_key), db: Session = Depends(get_db)):
        registrar = require_balochistan_registrar(actor)
        if "REGISTRAR" not in registrar.get("roles", []):
            raise HTTPException(status_code=403, detail="A Registrar role is required for the statutory decision.")
        record = db.get(PartnershipApplication, application_id)
        if record is None or record.jurisdiction != "BALOCHISTAN":
            raise HTTPException(status_code=404, detail="Partnership application not found.")
        if record.status != "UNDER_REVIEW":
            raise HTTPException(status_code=409, detail="A final decision requires an application under review.")
        previous = record.status
        record.status = "REGISTERED" if payload.decision == "REGISTER" else "REJECTED"
        record.registrar_note = payload.registrar_note
        record.official_registration_number = payload.official_registration_number
        record.decision_actor = registrar["registrar_id"]
        record.decision_at = utcnow()
        record_event(db, record, "REGISTRAR_" + payload.decision, previous,
                     registrar["registrar_id"], payload.registrar_note)
        db.commit()
        db.refresh(record)
        return record

    @router.get("/portal", include_in_schema=False)
    def applicant_portal():
        """Serve the synthetic applicant UI; authentication remains OIDC/API enforced."""
        return FileResponse(
            Path(__file__).parent / "static" / "balochistan_partnership_portal.html",
            media_type="text/html",
            headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
        )


    @router.get("/registrar-portal", include_in_schema=False)
    def registrar_portal():
        """Serve the synthetic Registrar workspace; every API operation remains role/scope protected."""
        return FileResponse(
            Path(__file__).parent / "static" / "balochistan_registrar_portal.html",
            media_type="text/html",
            headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
        )

    return router
