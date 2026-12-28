import hashlib
import json
import logging
import os
import time
import uuid
from datetime import datetime, timezone
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker
from .auth import require_role
from .models import Complaint, ComplaintEvent, ComplaintIdempotency
from .schemas import (AssignmentChange, CitizenTimelineEntry, ComplaintCreate,
    ComplaintOut, StaffComplaintOut, StatusChange)

DATABASE_URL = os.getenv("ISLAMABAD_POLICE_DATABASE_URL", "sqlite:///./islamabad_police_local.db")
if DATABASE_URL.startswith("sqlite") and os.getenv("APP_ENV", "development").lower() == "production":
    raise RuntimeError("Production must use the agency-approved PostgreSQL database.")
_engine_args = {"connect_args": {"check_same_thread": False}} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, pool_pre_ping=True, **_engine_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

app = FastAPI(title="Islamabad Police Citizen and Officer API", version="0.2.0",
              description="Agency-local complaint intake and administrative workflow. Not an FIR registration or legal determination.")


logger = logging.getLogger("islamabad_police.api")


@app.middleware("http")
async def request_context_and_safe_access_log(request: Request, call_next):
    # Always mint the identifier server-side; never trust a caller-supplied value.
    request_id = str(uuid.uuid4())
    request.state.request_id = request_id
    started = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-ID"] = request_id
        return response
    finally:
        route = request.scope.get("route")
        route_template = getattr(route, "path", None) or "unmatched"
        # Do not log query strings, request/response bodies, identity claims or headers.
        logger.info(json.dumps({
            "event": "http_request",
            "request_id": request_id,
            "method": request.method,
            "route": route_template,
            "status_code": status_code,
            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
        }, separators=(",", ":"), sort_keys=True))


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def _event(db: Session, complaint_id: str, actor: str, event_type: str,
           from_status: str | None = None, to_status: str | None = None,
           note: str | None = None) -> None:
    db.add(ComplaintEvent(event_id=str(uuid.uuid4()), complaint_id=complaint_id,
        actor_subject=actor, event_type=event_type, from_status=from_status,
        to_status=to_status, note=note))

@app.get("/health/live")
def liveness():
    # Process-only check; deliberately does not depend on the database.
    return {"status": "ok"}


@app.get("/health/ready")
def readiness(db: Session = Depends(get_db)):
    # Keep dependency failures generic; never expose database URLs or driver errors.
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=503, detail="Service is not ready.") from exc
    return {"status": "ready"}


@app.get("/health")
def health():
    # Backwards-compatible process liveness endpoint.
    return {"status": "ok", "agency": "ISLAMABAD_POLICE", "mode": "non-operational-foundation"}

@app.get("/api/v1/citizen/services")
def citizen_services():
    return [
        {"code": "GENERAL", "label": "General complaint", "description": "Submit a non-emergency public-service concern."},
        {"code": "LOST_PROPERTY", "label": "Lost property", "description": "Record a lost-property concern for administrative review."},
        {"code": "PROPERTY_CONCERN", "label": "Property concern", "description": "Submit a property-related concern for review."},
        {"code": "PUBLIC_SAFETY", "label": "Public safety concern", "description": "Share a non-emergency public-safety concern."},
        {"code": "POLICE_CONDUCT", "label": "Police conduct", "description": "Submit a concern about police conduct for appropriate review."},
        {"code": "TRAFFIC", "label": "Traffic concern", "description": "Submit a non-emergency traffic-related concern."},
        {"code": "OTHER", "label": "Other", "description": "Submit another administrative concern."}
    ]

@app.post("/api/v1/citizen/complaints", response_model=ComplaintOut, status_code=201)
def create_complaint(payload: ComplaintCreate,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key",
        min_length=16, max_length=128, pattern=r"^[A-Za-z0-9._~-]+$"),
    principal: dict = Depends(require_role("CITIZEN")), db: Session = Depends(get_db)):
    subject = principal["subject"]
    normalized_payload = payload.model_dump(mode="json")
    normalized_payload["description"] = normalized_payload["description"].strip()
    payload_hash = hashlib.sha256(json.dumps(
        normalized_payload, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")).hexdigest()
    key_hash = hashlib.sha256(idempotency_key.encode("utf-8")).hexdigest() if idempotency_key else None

    if key_hash:
        previous = db.scalar(select(ComplaintIdempotency).where(
            ComplaintIdempotency.citizen_subject == subject,
            ComplaintIdempotency.key_hash == key_hash,
        ))
        if previous:
            if previous.payload_hash != payload_hash:
                raise HTTPException(status_code=409, detail="Idempotency key was already used with a different request.")
            existing = db.get(Complaint, previous.complaint_id)
            if existing is None:
                raise HTTPException(status_code=409, detail="The original submission is no longer available.")
            return existing

    complaint_id = str(uuid.uuid4())
    reference = "IPD-" + uuid.uuid4().hex[:12].upper()
    item = Complaint(complaint_id=complaint_id, reference=reference,
        citizen_subject=subject, category=payload.category,
        description=normalized_payload["description"], area_label=payload.area_label, status="RECEIVED")
    db.add(item)
    _event(db, complaint_id, subject, "COMPLAINT_SUBMITTED", to_status="RECEIVED")
    if key_hash:
        db.add(ComplaintIdempotency(
            idempotency_id=str(uuid.uuid4()), citizen_subject=subject,
            key_hash=key_hash, payload_hash=payload_hash, complaint_id=complaint_id,
        ))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if not key_hash:
            raise
        # A concurrent retry may win the unique-key insert. Return its result only
        # when the normalized request body is identical.
        previous = db.scalar(select(ComplaintIdempotency).where(
            ComplaintIdempotency.citizen_subject == subject,
            ComplaintIdempotency.key_hash == key_hash,
        ))
        if previous is None:
            raise
        if previous.payload_hash != payload_hash:
            raise HTTPException(status_code=409, detail="Idempotency key was already used with a different request.")
        existing = db.get(Complaint, previous.complaint_id)
        if existing is None:
            raise HTTPException(status_code=409, detail="The original submission is no longer available.")
        return existing
    db.refresh(item)
    return item

@app.get("/api/v1/citizen/complaints", response_model=list[ComplaintOut])
def list_own_complaints(principal: dict = Depends(require_role("CITIZEN")),
                        db: Session = Depends(get_db)):
    return list(db.scalars(select(Complaint).where(
        Complaint.citizen_subject == principal["subject"]
    ).order_by(Complaint.created_at.desc()).limit(100)))

def _owned_complaint(db: Session, complaint_id: str, principal: dict) -> Complaint:
    item = db.scalar(select(Complaint).where(
        Complaint.complaint_id == complaint_id,
        Complaint.citizen_subject == principal["subject"]
    ))
    if item is None:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    return item

@app.get("/api/v1/citizen/complaints/{complaint_id}", response_model=ComplaintOut)
def citizen_complaint_detail(complaint_id: str,
    principal: dict = Depends(require_role("CITIZEN")), db: Session = Depends(get_db)):
    return _owned_complaint(db, complaint_id, principal)

@app.get("/api/v1/citizen/complaints/{complaint_id}/timeline",
         response_model=list[CitizenTimelineEntry])
def citizen_complaint_timeline(complaint_id: str,
    principal: dict = Depends(require_role("CITIZEN")), db: Session = Depends(get_db)):
    item = _owned_complaint(db, complaint_id, principal)
    events = db.scalars(select(ComplaintEvent).where(
        ComplaintEvent.complaint_id == item.complaint_id
    ).order_by(ComplaintEvent.occurred_at.asc()))
    public_names = {
        "COMPLAINT_SUBMITTED": "Complaint received",
        "UNIT_ASSIGNED": "Complaint assigned for review",
        "STATUS_CHANGED": "Complaint status updated"
    }
    # Deliberately omit internal notes, staff identities, and organisational unit names.
    return [CitizenTimelineEntry(
        event=public_names[event.event_type],
        status=event.to_status,
        occurred_at=event.occurred_at
    ) for event in events if event.event_type in public_names]

@app.get("/api/v1/staff/intake", response_model=list[StaffComplaintOut])
def unassigned_intake(principal: dict = Depends(require_role("UNIT_ADMIN")),
                      db: Session = Depends(get_db)):
    # Agency-wide intake is a separate signed permission, not implied by a local unit role.
    if principal.get("agency_intake") is not True:
        raise HTTPException(status_code=403, detail="Agency-wide intake permission is required.")
    return list(db.scalars(select(Complaint).where(
        Complaint.assigned_unit.is_(None)
    ).order_by(Complaint.created_at.asc()).limit(100)))

@app.get("/api/v1/staff/complaints", response_model=list[StaffComplaintOut])
def staff_queue(unit: str = Query(min_length=2, max_length=80),
    principal: dict = Depends(require_role("OFFICER", "SUPERVISOR", "UNIT_ADMIN")),
    db: Session = Depends(get_db)):
    scopes = principal.get("org_units")
    if not isinstance(scopes, list) or unit not in scopes:
        raise HTTPException(status_code=403, detail="Officer is not authorised for this organisational unit.")
    return list(db.scalars(select(Complaint).where(
        Complaint.assigned_unit == unit
    ).order_by(Complaint.created_at.desc()).limit(200)))

def _scoped_complaint(db: Session, complaint_id: str, principal: dict) -> Complaint:
    item = db.get(Complaint, complaint_id)
    if item is None or not item.assigned_unit or item.assigned_unit not in principal.get("org_units", []):
        raise HTTPException(status_code=404, detail="Complaint not found.")
    return item

@app.get("/api/v1/staff/complaints/{complaint_id}", response_model=StaffComplaintOut)
def staff_complaint_detail(complaint_id: str,
    principal: dict = Depends(require_role("OFFICER", "SUPERVISOR", "UNIT_ADMIN")),
    db: Session = Depends(get_db)):
    return _scoped_complaint(db, complaint_id, principal)

@app.post("/api/v1/staff/complaints/{complaint_id}/assignment", response_model=StaffComplaintOut)
def assign_complaint(complaint_id: str, payload: AssignmentChange,
    principal: dict = Depends(require_role("SUPERVISOR", "UNIT_ADMIN")),
    db: Session = Depends(get_db)):
    if payload.unit not in principal.get("org_units", []):
        raise HTTPException(status_code=403, detail="Supervisor is not authorised for the target unit.")
    item = db.get(Complaint, complaint_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    scopes = principal.get("org_units", [])
    previous_unit = item.assigned_unit
    if previous_unit is not None and previous_unit not in scopes:
        raise HTTPException(status_code=404, detail="Complaint not found.")
    previous_status = item.status
    item.assigned_unit = payload.unit
    if item.status == "RECEIVED":
        item.status = "ASSIGNED"
    item.updated_at = datetime.now(timezone.utc)
    _event(db, item.complaint_id, principal["subject"], "UNIT_ASSIGNED",
           from_status=previous_status, to_status=item.status,
           note=payload.note or f"Assigned from {previous_unit or 'unassigned'} to {payload.unit}")
    db.commit()
    db.refresh(item)
    return item

@app.patch("/api/v1/staff/complaints/{complaint_id}/status", response_model=StaffComplaintOut)
def change_status(complaint_id: str, payload: StatusChange,
    principal: dict = Depends(require_role("OFFICER", "SUPERVISOR", "UNIT_ADMIN")),
    db: Session = Depends(get_db)):
    item = _scoped_complaint(db, complaint_id, principal)
    transitions = {"RECEIVED": {"UNDER_REVIEW", "ASSIGNED"},
        "UNDER_REVIEW": {"ASSIGNED", "AWAITING_INFORMATION", "RESOLVED"},
        "ASSIGNED": {"UNDER_REVIEW", "AWAITING_INFORMATION", "RESOLVED"},
        "AWAITING_INFORMATION": {"UNDER_REVIEW", "RESOLVED"},
        "RESOLVED": {"CLOSED", "UNDER_REVIEW"}, "CLOSED": set()}
    if payload.status not in transitions[item.status]:
        raise HTTPException(status_code=409, detail="Status transition is not permitted.")
    previous = item.status
    item.status = payload.status
    item.updated_at = datetime.now(timezone.utc)
    _event(db, item.complaint_id, principal["subject"], "STATUS_CHANGED",
           from_status=previous, to_status=payload.status, note=payload.note)
    db.commit()
    db.refresh(item)
    return item

# Schema creation is migration-managed; application startup never mutates the database.
