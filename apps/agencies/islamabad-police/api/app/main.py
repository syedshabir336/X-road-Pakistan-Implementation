import os
import uuid
from datetime import datetime, timezone
from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from .auth import require_role
from .models import Complaint, ComplaintEvent
from .schemas import AssignmentChange, ComplaintCreate, ComplaintOut, StaffComplaintOut, StatusChange

DATABASE_URL = os.getenv("ISLAMABAD_POLICE_DATABASE_URL", "sqlite:///./islamabad_police_local.db")
if DATABASE_URL.startswith("sqlite") and os.getenv("APP_ENV", "development").lower() == "production":
    raise RuntimeError("Production must use the agency-approved PostgreSQL database.")
_engine_args = {"connect_args": {"check_same_thread": False}} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, pool_pre_ping=True, **_engine_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

app = FastAPI(title="Islamabad Police Citizen and Officer API", version="0.1.0",
              description="Agency-local complaint intake and administrative workflow. Not an FIR registration or legal determination.")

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

@app.get("/health")
def health():
    return {"status": "ok", "agency": "ISLAMABAD_POLICE", "mode": "non-operational-foundation"}

@app.post("/api/v1/citizen/complaints", response_model=ComplaintOut, status_code=201)
def create_complaint(payload: ComplaintCreate,
    principal: dict = Depends(require_role("CITIZEN")), db: Session = Depends(get_db)):
    complaint_id = str(uuid.uuid4())
    reference = "IPD-" + uuid.uuid4().hex[:12].upper()
    item = Complaint(complaint_id=complaint_id, reference=reference,
        citizen_subject=principal["subject"], category=payload.category,
        description=payload.description.strip(), area_label=payload.area_label, status="RECEIVED")
    db.add(item)
    _event(db, complaint_id, principal["subject"], "COMPLAINT_SUBMITTED", to_status="RECEIVED")
    db.commit()
    db.refresh(item)
    return item

@app.get("/api/v1/citizen/complaints", response_model=list[ComplaintOut])
def list_own_complaints(principal: dict = Depends(require_role("CITIZEN")),
                        db: Session = Depends(get_db)):
    # Ownership comes only from verified OIDC sub; caller-supplied IDs are not accepted.
    return list(db.scalars(select(Complaint).where(
        Complaint.citizen_subject == principal["subject"]
    ).order_by(Complaint.created_at.desc()).limit(100)))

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
