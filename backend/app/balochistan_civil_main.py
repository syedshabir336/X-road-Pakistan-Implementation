import os
import json
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session, sessionmaker

from .balochistan_civil_auth import issue_access_token, verify_access_token, verify_password
from .balochistan_civil_models import (
    CivilRegistration, CivilRegistrationAudit, LocalGovernmentOffice,
)
from .balochistan_civil_schemas import (
    CivilAuthLogin, CivilAuthTokenOut, CivilRegistrationAuditOut, CivilRegistrationCreate, CivilRegistrationOut,
    CivilWorkflowAction, LocalGovernmentOfficeOut,
)
from .balochistan_civil_xroad_openapi import BALOCHISTAN_CIVIL_XROAD_OPENAPI


DATABASE_URL = os.getenv(
    "BALOCHISTAN_CIVIL_DATABASE_URL", "sqlite:///./balochistan_civil_synthetic.db"
)
CONNECT_ARGS = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=CONNECT_ARGS, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

VALID_ROLES = {"PROVINCIAL_ADMIN", "DISTRICT_ADMIN", "LOCAL_GOV_ADMIN", "REGISTRAR", "AUDITOR"}

def load_users() -> dict:
    try:
        users = json.loads(os.getenv("BALOCHISTAN_CIVIL_DEMO_USERS", "{}"))
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=503, detail="Authentication configuration is invalid.") from exc
    if not isinstance(users, dict) or not users:
        raise HTTPException(status_code=503, detail="No users configured; authentication is disabled.")
    return users


def current_user(authorization: str | None = Header(default=None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Bearer authentication required.")
    claims = verify_access_token(authorization.removeprefix("Bearer ").strip())
    if not claims or claims.get("role") not in VALID_ROLES:
        raise HTTPException(status_code=401, detail="Invalid or expired bearer token.")
    return claims

def require_record_scope(record, user):
    role = user["role"]
    if role == "PROVINCIAL_ADMIN":
        return
    if role == "DISTRICT_ADMIN" and user.get("district_code") == record.district_code:
        return
    if role in {"LOCAL_GOV_ADMIN", "REGISTRAR", "AUDITOR"} and user.get("office_code") == record.local_government_code:
        return
    raise HTTPException(status_code=403, detail="Your assigned jurisdiction does not cover this record.")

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
    with SessionLocal() as db:
        if db.query(LocalGovernmentOffice).count() == 0:
            db.add_all([
                LocalGovernmentOffice(office_code="LG-DEMO-QTA", office_name="Quetta Municipal Corporation (Demo)", office_type="MUNICIPAL_CORPORATION", district_code="BA-SYN-QTA", district_name="Quetta (Demo)", tehsil_or_town="Quetta (Demo)", is_demo=True, data_classification="SYNTHETIC"),
                LocalGovernmentOffice(office_code="LG-DEMO-GWD", office_name="Gwadar Municipal Committee (Demo)", office_type="MUNICIPAL_COMMITTEE", district_code="BA-SYN-GWD", district_name="Gwadar (Demo)", tehsil_or_town="Gwadar (Demo)", is_demo=True, data_classification="SYNTHETIC"),
                LocalGovernmentOffice(office_code="LG-DEMO-TB", office_name="Turbat Town Committee (Demo)", office_type="TOWN_COMMITTEE", district_code="BA-SYN-TBT", district_name="Kech (Demo)", tehsil_or_town="Turbat (Demo)", is_demo=True, data_classification="SYNTHETIC"),
                LocalGovernmentOffice(office_code="LG-DEMO-QTA-DC", office_name="Quetta District Council (Demo)", office_type="DISTRICT_COUNCIL", district_code="BA-SYN-QTA", district_name="Quetta (Demo)", tehsil_or_town="Rural Quetta (Demo)", is_demo=True, data_classification="SYNTHETIC"),
            ])
            db.commit()
    yield


app = FastAPI(
    title="Balochistan Local Government — Civil Registration (Synthetic)",
    version="0.2.0",
    description=(
        "Birth, death and marriage registration workflow demonstrator. "
        "Synthetic data only; not an official government service. No real certificates "
        "are issued. Registration, record, history and workflow routes require the "
        "short-lived signed bearer tokens issued by the login endpoint and jurisdiction-scoped roles. "
        "Do not expose this service publicly or use real personal data."
    ),
    lifespan=lifespan,
)


@app.get("/xroad/openapi.json", include_in_schema=False)
def xroad_openapi_description():
    return JSONResponse(content=BALOCHISTAN_CIVIL_XROAD_OPENAPI)


@app.post("/auth/token", response_model=CivilAuthTokenOut, tags=["authentication"])
def login(payload: CivilAuthLogin):
    user = load_users().get(payload.username)
    if (not isinstance(user, dict) or user.get("role") not in VALID_ROLES
        or not isinstance(user.get("subject"), str) or not verify_password(payload.password, user)):
        raise HTTPException(status_code=401, detail="Invalid username or password.")
    try:
        ttl = int(os.getenv("BALOCHISTAN_CIVIL_ACCESS_TOKEN_TTL_SECONDS", "900"))
        if not 60 <= ttl <= 3600:
            raise ValueError
        token = issue_access_token(user, ttl_seconds=ttl)
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=503, detail="Authentication signing configuration is invalid.") from exc
    return CivilAuthTokenOut(access_token=token, expires_in=ttl)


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


@app.get(
    "/api/v1/balochistan/local-government-offices",
    response_model=list[LocalGovernmentOfficeOut],
    tags=["local-government"],
)
def list_local_government_offices(
    office_type: str | None = Query(default=None, pattern="^(MUNICIPAL_CORPORATION|MUNICIPAL_COMMITTEE|TOWN_COMMITTEE|DISTRICT_COUNCIL)$"),
    district_code: str | None = None,
    db: Session = Depends(get_db),
):
    stmt = select(LocalGovernmentOffice).order_by(LocalGovernmentOffice.district_name, LocalGovernmentOffice.office_name)
    if office_type:
        stmt = stmt.where(LocalGovernmentOffice.office_type == office_type)
    if district_code:
        stmt = stmt.where(LocalGovernmentOffice.district_code == district_code)
    return list(db.scalars(stmt).all())


@app.post(
    "/api/v1/balochistan/civil-registrations",
    response_model=CivilRegistrationOut,
    status_code=201,
    tags=["civil-registration"],
)
def create_registration(payload: CivilRegistrationCreate, user: dict = Depends(current_user), db: Session = Depends(get_db)):
    office = db.get(LocalGovernmentOffice, payload.local_government_code)
    if office is None:
        raise HTTPException(status_code=422, detail="Unknown local-government office code.")
    if not office.is_demo or office.data_classification != "SYNTHETIC":
        raise HTTPException(status_code=409, detail="This demonstrator accepts synthetic office records only.")
    if user["role"] == "AUDITOR":
        raise HTTPException(status_code=403, detail="Auditors have read-only access.")
    if user["role"] == "DISTRICT_ADMIN" and user.get("district_code") != office.district_code:
        raise HTTPException(status_code=403, detail="Office is outside your assigned district.")
    if user["role"] in {"LOCAL_GOV_ADMIN", "REGISTRAR"} and user.get("office_code") != office.office_code:
        raise HTTPException(status_code=403, detail="Office is outside your assigned jurisdiction.")
    registration_id = str(uuid4())
    prefix = {"BIRTH": "BR", "DEATH": "DR", "MARRIAGE": "MR"}[payload.event_type]
    registration_data = payload.model_dump()
    registration_data.update({
        "local_government_name": office.office_name,
        "district_code": office.district_code,
        "district_name": office.district_name,
        "tehsil_or_town": office.tehsil_or_town,
    })
    registration = CivilRegistration(
        registration_id=registration_id,
        registration_number=f"BA-DEMO-{prefix}-{uuid4().hex[:10].upper()}",
        **registration_data,
        status="SUBMITTED",
        data_classification="SYNTHETIC",
    )
    db.add(registration)
    db.add(CivilRegistrationAudit(
        audit_id=str(uuid4()), registration_id=registration_id,
        previous_status=None, new_status="SUBMITTED", actor=user["subject"],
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
    user: dict = Depends(current_user),
    db: Session = Depends(get_db),
):
    stmt = select(CivilRegistration).order_by(CivilRegistration.created_at.desc())
    if event_type:
        stmt = stmt.where(CivilRegistration.event_type == event_type)
    if status:
        stmt = stmt.where(CivilRegistration.status == status)
    if local_government_code:
        stmt = stmt.where(CivilRegistration.local_government_code == local_government_code)
    if user["role"] == "DISTRICT_ADMIN":
        stmt = stmt.where(CivilRegistration.district_code == user.get("district_code"))
    elif user["role"] != "PROVINCIAL_ADMIN":
        stmt = stmt.where(CivilRegistration.local_government_code == user.get("office_code"))
    return list(db.scalars(stmt.limit(limit)).all())


@app.get(
    "/api/v1/balochistan/civil-registrations/{registration_id}",
    response_model=CivilRegistrationOut,
    tags=["civil-registration"],
)
def get_registration(registration_id: str, user: dict = Depends(current_user), db: Session = Depends(get_db)):
    record = db.get(CivilRegistration, registration_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Civil registration record not found")
    require_record_scope(record, user)
    return record


@app.post(
    "/api/v1/balochistan/civil-registrations/{registration_id}/workflow",
    response_model=CivilRegistrationOut,
    tags=["civil-registration-workflow"],
)
def progress_registration(
    registration_id: str,
    payload: CivilWorkflowAction,
    user: dict = Depends(current_user),
    db: Session = Depends(get_db),
):
    record = db.get(CivilRegistration, registration_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Civil registration record not found")
    require_record_scope(record, user)
    permissions = {"PROVINCIAL_ADMIN": {"START_REVIEW", "APPROVE", "REJECT", "ISSUE_CERTIFICATE"}, "DISTRICT_ADMIN": {"APPROVE", "REJECT"}, "LOCAL_GOV_ADMIN": {"APPROVE", "REJECT"}, "REGISTRAR": {"START_REVIEW", "ISSUE_CERTIFICATE"}, "AUDITOR": set()}
    if payload.action not in permissions[user["role"]]:
        raise HTTPException(status_code=403, detail="Your role cannot perform this workflow action.")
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
        actor=user["subject"], note=payload.note,
    ))
    db.commit()
    db.refresh(record)
    return record


@app.get(
    "/api/v1/balochistan/civil-registrations/{registration_id}/history",
    response_model=list[CivilRegistrationAuditOut],
    tags=["civil-registration-workflow"],
)
def registration_history(registration_id: str, user: dict = Depends(current_user), db: Session = Depends(get_db)):
    record = db.get(CivilRegistration, registration_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Civil registration record not found")
    require_record_scope(record, user)
    stmt = select(CivilRegistrationAudit).where(
        CivilRegistrationAudit.registration_id == registration_id
    ).order_by(CivilRegistrationAudit.occurred_at)
    return list(db.scalars(stmt).all())
