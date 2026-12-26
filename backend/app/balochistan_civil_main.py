import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session, sessionmaker

from .balochistan_civil_models import (
    BalochistanCivilBase, CivilRegistration, CivilRegistrationAudit,
)
from .balochistan_civil_schemas import (
    CivilRegistrationAuditOut, CivilRegistrationCreate, CivilRegistrationOut,
    CivilWorkflowAction,
)
from .balochistan_civil_xroad_openapi import BALOCHISTAN_CIVIL_XROAD_OPENAPI


DATABASE_URL = os.getenv(
    "BALOCHISTAN_CIVIL_DATABASE_URL", "sqlite:///./balochistan_civil_synthetic.db"
)
CONNECT_ARGS = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=CONNECT_ARGS, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

TRANSITIONS = {
    ("SUBMITTED", "START_REVIEW"): "UNDER_REVIEW",
    ("UNDER_REVIEW", "APPROVE"): "APPROVED",
    ("UNDER_REVIEW", "REJECT"): "REJECTED",
    ("APPROVED", "ISSUE_CERTIFICATE"): "CERTIFICATE_ISSUED",
}


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_: FastAPI):
    BalochistanCivilBase.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="Balochistan Local Government — Civil Registration (Synthetic)",
    version="0.1.0",
    description=(
        "Birth, death and marriage registration workflow demonstrator. "
        "Synthetic data only; not an official government service. No real certificates "
        "are issued. Workflow endpoints are unauthenticated demo controls and must not "
        "be exposed to the public internet or used with real personal data."
    ),
    lifespan=lifespan,
)


@app.get("/xroad/openapi.json", include_in_schema=False)
def xroad_openapi_description():
    return JSONResponse(content=BALOCHISTAN_CIVIL_XROAD_OPENAPI)


@app.get("/health", tags=["operations"])
def health():
    return {"status": "ok", "service": "balochistan-civil-registration-demo", "data_classification": "SYNTHETIC"}


@app.get("/health/ready", tags=["operations"])
def readiness(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Civil registration database is not ready") from exc
    return {"status": "ready", "database": "reachable", "data_classification": "SYNTHETIC"}


@app.post(
    "/api/v1/balochistan/civil-registrations",
    response_model=CivilRegistrationOut,
    status_code=201,
    tags=["civil-registration"],
)
def create_registration(payload: CivilRegistrationCreate, db: Session = Depends(get_db)):
    registration_id = str(uuid4())
    prefix = {"BIRTH": "BR", "DEATH": "DR", "MARRIAGE": "MR"}[payload.event_type]
    registration = CivilRegistration(
        registration_id=registration_id,
        registration_number=f"BA-DEMO-{prefix}-{uuid4().hex[:10].upper()}",
        **payload.model_dump(),
        status="SUBMITTED",
        data_classification="SYNTHETIC",
    )
    db.add(registration)
    db.add(CivilRegistrationAudit(
        audit_id=str(uuid4()), registration_id=registration_id,
        previous_status=None, new_status="SUBMITTED", actor="DEMO-SYSTEM",
        note="Synthetic demonstration application received.",
    ))
    db.commit()
    db.refresh(registration)
    return registration


@app.get(
    "/api/v1/balochistan/civil-registrations",
    response_model=list[CivilRegistrationOut],
    tags=["civil-registration"],
)
def list_registrations(
    event_type: str | None = Query(default=None, pattern="^(BIRTH|DEATH|MARRIAGE)$"),
    status: str | None = None,
    local_government_code: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    stmt = select(CivilRegistration).order_by(CivilRegistration.created_at.desc())
    if event_type:
        stmt = stmt.where(CivilRegistration.event_type == event_type)
    if status:
        stmt = stmt.where(CivilRegistration.status == status)
    if local_government_code:
        stmt = stmt.where(CivilRegistration.local_government_code == local_government_code)
    return list(db.scalars(stmt.limit(limit)).all())


@app.get(
    "/api/v1/balochistan/civil-registrations/{registration_id}",
    response_model=CivilRegistrationOut,
    tags=["civil-registration"],
)
def get_registration(registration_id: str, db: Session = Depends(get_db)):
    record = db.get(CivilRegistration, registration_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Civil registration record not found")
    return record


@app.post(
    "/api/v1/balochistan/civil-registrations/{registration_id}/workflow",
    response_model=CivilRegistrationOut,
    tags=["civil-registration-workflow"],
)
def progress_registration(
    registration_id: str,
    payload: CivilWorkflowAction,
    db: Session = Depends(get_db),
):
    record = db.get(CivilRegistration, registration_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Civil registration record not found")
    next_status = TRANSITIONS.get((record.status, payload.action))
    if next_status is None:
        raise HTTPException(
            status_code=409,
            detail=f"Action {payload.action} is not permitted while record is {record.status}.",
        )
    previous_status = record.status
    record.status = next_status
    if next_status == "CERTIFICATE_ISSUED":
        prefix = {"BIRTH": "BRC", "DEATH": "DRC", "MARRIAGE": "MRC"}[record.event_type]
        record.certificate_number = f"BA-DEMO-{prefix}-{uuid4().hex[:10].upper()}"
    db.add(CivilRegistrationAudit(
        audit_id=str(uuid4()), registration_id=registration_id,
        previous_status=previous_status, new_status=next_status,
        actor=payload.actor, note=payload.note,
    ))
    db.commit()
    db.refresh(record)
    return record


@app.get(
    "/api/v1/balochistan/civil-registrations/{registration_id}/history",
    response_model=list[CivilRegistrationAuditOut],
    tags=["civil-registration-workflow"],
)
def registration_history(registration_id: str, db: Session = Depends(get_db)):
    if db.get(CivilRegistration, registration_id) is None:
        raise HTTPException(status_code=404, detail="Civil registration record not found")
    stmt = select(CivilRegistrationAudit).where(
        CivilRegistrationAudit.registration_id == registration_id
    ).order_by(CivilRegistrationAudit.occurred_at)
    return list(db.scalars(stmt).all())
