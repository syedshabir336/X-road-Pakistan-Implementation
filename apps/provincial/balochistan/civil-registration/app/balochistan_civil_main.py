import os
import json
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from .balochistan_civil_auth import generate_api_key, hash_api_key, hash_password, issue_access_token, verify_access_token, verify_password
from .balochistan_civil_models import (
    CivilApiKey, CivilApiKeyRole, CivilRegistration, CivilRegistrationAudit, CivilSecurityAudit,
    CivilLoginThrottle, CivilUser, CivilUserRole, LocalGovernmentOffice,
)
from .balochistan_civil_schemas import (
    CivilApiKeyCreate, CivilApiKeyCreated, CivilApiKeyOut, CivilAuthLogin, CivilAuthTokenOut,
    CivilRegistrationAuditOut, CivilRegistrationCreate, CivilRegistrationOut, CivilUserCreate,
    CivilUserOut, CivilUserRolesUpdate, CivilUserStatusUpdate, CivilApiKeyRolesUpdate,
    CivilWorkflowAction, LocalGovernmentOfficeOut,
)
from .balochistan_civil_xroad_openapi import BALOCHISTAN_CIVIL_XROAD_OPENAPI


DATABASE_URL = os.getenv(
    "BALOCHISTAN_CIVIL_DATABASE_URL", "sqlite:///./balochistan_civil_synthetic.db"
)
OIDC_REQUIRED = os.getenv("OIDC_REQUIRED", "false").lower() == "true"
CONNECT_ARGS = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=CONNECT_ARGS, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


VALID_ROLES = {
    "PROVINCIAL_ADMIN", "DISTRICT_ADMIN", "LOCAL_GOV_ADMIN", "REGISTRAR", "AUDITOR",
    "REGISTRATION_OFFICER", "SYSTEM_ADMINISTRATOR", "SECURITY_OFFICER",
    "SERVICE_ADMINISTRATOR", "OBSERVER",
}
XROAD_API_KEY_ROLES = {
    "REGISTRATION_OFFICER", "SYSTEM_ADMINISTRATOR", "SECURITY_OFFICER",
    "SERVICE_ADMINISTRATOR", "OBSERVER",
}


def has_role(user: dict, *roles: str) -> bool:
    return bool(set(user.get("roles", [])) & set(roles))


def validate_user_scope(db: Session, roles: list[str], district_code: str | None, office_code: str | None):
    """Validate and normalize the jurisdiction attached to a human account."""
    office_roles = {"LOCAL_GOV_ADMIN", "REGISTRAR", "AUDITOR"}
    if "DISTRICT_ADMIN" in roles and not district_code:
        raise HTTPException(status_code=422, detail="DISTRICT_ADMIN accounts require a district_code.")
    if set(roles) & office_roles and not office_code:
        raise HTTPException(status_code=422, detail="Local-government, Registrar and Auditor accounts require an office_code.")
    office = db.get(LocalGovernmentOffice, office_code) if office_code else None
    if office_code and office is None:
        raise HTTPException(status_code=422, detail="The assigned office_code does not exist.")
    if office is not None:
        if district_code and district_code != office.district_code:
            raise HTTPException(status_code=422, detail="The office_code does not belong to the assigned district_code.")
        district_code = office.district_code
    return district_code, office_code


def security_event(db: Session, actor: str, event_type: str, target: str, details: str | None = None):
    db.add(CivilSecurityAudit(
        event_id=str(uuid4()), actor=actor, event_type=event_type,
        target=target, details=details,
    ))


def bootstrap_users(db: Session):
    raw = os.getenv("BALOCHISTAN_CIVIL_BOOTSTRAP_USERS", "")
    if not raw:
        return
    try:
        users = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError("BALOCHISTAN_CIVIL_BOOTSTRAP_USERS must be valid JSON.") from exc
    if not isinstance(users, dict):
        raise RuntimeError("BALOCHISTAN_CIVIL_BOOTSTRAP_USERS must be a JSON object.")
    for username, entry in users.items():
        if not isinstance(entry, dict) or db.query(CivilUser).filter_by(username=username).first():
            continue
        roles = entry.get("roles", [])
        if not isinstance(roles, list) or not roles or not set(roles).issubset(VALID_ROLES):
            raise RuntimeError(f"Bootstrap user {username!r} has invalid roles.")
        required = {"subject"} if OIDC_REQUIRED else {"subject", "password_salt", "password_hash"}
        if not required.issubset(entry):
            raise RuntimeError(f"Bootstrap user {username!r} is missing credentials.")
        try:
            district_code, office_code = validate_user_scope(
                db, sorted(set(roles)), entry.get("district_code"), entry.get("office_code")
            )
        except HTTPException as exc:
            raise RuntimeError(f"Bootstrap user {username!r} has invalid jurisdiction: {exc.detail}") from exc
        password_data = hash_password(secrets.token_urlsafe(48)) if OIDC_REQUIRED else entry
        user = CivilUser(
            user_id=str(uuid4()), username=username, subject=entry["subject"],
            password_salt=password_data["password_salt"], password_hash=password_data["password_hash"],
            is_active=True, district_code=district_code, office_code=office_code,
        )
        db.add(user)
        db.flush()
        db.add_all([CivilUserRole(user_id=user.user_id, role=role) for role in sorted(set(roles))])
        security_event(db, "bootstrap", "USER_BOOTSTRAPPED", username, ",".join(sorted(set(roles))))
    db.commit()




def login_throttle_settings():
    try:
        maximum = int(os.getenv("BALOCHISTAN_CIVIL_LOGIN_MAX_FAILURES", "5"))
        window = int(os.getenv("BALOCHISTAN_CIVIL_LOGIN_WINDOW_SECONDS", "300"))
        lockout = int(os.getenv("BALOCHISTAN_CIVIL_LOGIN_LOCKOUT_SECONDS", "300"))
        if not (1 <= maximum <= 20 and 30 <= window <= 3600 and 30 <= lockout <= 86400):
            raise ValueError
        return maximum, window, lockout
    except ValueError as exc:
        raise HTTPException(status_code=503, detail="Login throttling configuration is invalid.") from exc


def utc_datetime(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def check_login_lockout(db: Session, username_key: str, now: datetime):
    attempt = db.get(CivilLoginThrottle, username_key)
    if attempt is not None and attempt.locked_until is not None:
        remaining = int((utc_datetime(attempt.locked_until) - now).total_seconds() + 0.999)
        if remaining > 0:
            raise HTTPException(status_code=429, detail="Too many failed login attempts. Try again later.",
                                headers={"Retry-After": str(remaining)})


def record_login_failure(db: Session, username_key: str, now: datetime, maximum: int, window_seconds: int, lockout_seconds: int):
    attempt = db.scalar(select(CivilLoginThrottle).where(
        CivilLoginThrottle.username_key == username_key).with_for_update())
    if attempt is None:
        attempt = CivilLoginThrottle(username_key=username_key, failure_count=1,
                                     window_started_at=now, updated_at=now)
        db.add(attempt)
    else:
        if (now - utc_datetime(attempt.window_started_at)).total_seconds() >= window_seconds:
            attempt.failure_count, attempt.window_started_at, attempt.locked_until = 1, now, None
        else:
            attempt.failure_count += 1
        attempt.updated_at = now
    if attempt.failure_count >= maximum:
        attempt.locked_until = now + timedelta(seconds=lockout_seconds)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        attempt = db.scalar(select(CivilLoginThrottle).where(
            CivilLoginThrottle.username_key == username_key).with_for_update())
        if attempt is None:
            raise
        if (now - utc_datetime(attempt.window_started_at)).total_seconds() >= window_seconds:
            attempt.failure_count, attempt.window_started_at, attempt.locked_until = 1, now, None
        else:
            attempt.failure_count += 1
        attempt.updated_at = now
        if attempt.failure_count >= maximum:
            attempt.locked_until = now + timedelta(seconds=lockout_seconds)
        db.commit()
    return db.get(CivilLoginThrottle, username_key)


def check_xroad_client(client: str | None):
    require_xroad = os.getenv("BALOCHISTAN_CIVIL_REQUIRE_XROAD_CLIENT", "true").lower() in {"1", "true", "yes"}
    allowed = {
        item.strip() for item in os.getenv("BALOCHISTAN_CIVIL_XROAD_ALLOWED_CLIENTS", "").split(",")
        if item.strip()
    }
    if not client:
        if require_xroad:
            raise HTTPException(status_code=403, detail="An X-Road consumer identity is required.")
        return None
    if client not in allowed:
        raise HTTPException(status_code=403, detail="This X-Road consumer subsystem is not authorised for the civil-registry service.")
    return client


def xroad_client_dependency(x_road_client: str | None = Header(default=None, alias="X-Road-Client")):
    return check_xroad_client(x_road_client)


def authenticated_user(
    authorization: str | None = Header(default=None),
    x_road_client: str | None = Header(default=None, alias="X-Road-Client"),
    db: Session = Depends(get_db),
):
    check_xroad_client(x_road_client)
    if not authorization:
        raise HTTPException(status_code=401, detail="Authentication required.")
    if authorization.startswith("Bearer "):
        claims = verify_access_token(authorization.removeprefix("Bearer ").strip())
        if not claims:
            raise HTTPException(status_code=401, detail="Invalid or expired bearer token.")
        user = (db.scalar(select(CivilUser).where(CivilUser.subject == claims["subject"]))
                if OIDC_REQUIRED else db.get(CivilUser, claims["user_id"]))
        if user is None or not user.is_active:
            raise HTTPException(status_code=401, detail="User account is inactive or no longer exists.")
        roles = list(db.scalars(select(CivilUserRole.role).where(CivilUserRole.user_id == user.user_id)))
        if not roles:
            raise HTTPException(status_code=403, detail="User has no assigned roles.")
        return {
            "user_id": user.user_id, "subject": user.subject, "username": user.username,
            "roles": roles, "district_code": user.district_code, "office_code": user.office_code,
        }
    prefix = "X-Road-ApiKey token="
    if authorization.startswith(prefix):
        raw_key = authorization[len(prefix):].strip()
        key = db.scalar(select(CivilApiKey).where(CivilApiKey.key_hash == hash_api_key(raw_key), CivilApiKey.is_active.is_(True)))
        if key is None:
            raise HTTPException(status_code=401, detail="Invalid or revoked API key.")
        roles = list(db.scalars(select(CivilApiKeyRole.role).where(CivilApiKeyRole.api_key_id == key.api_key_id)))
        key.last_used_at = datetime.now(timezone.utc)
        db.commit()
        return {"subject": f"api-key:{key.api_key_id}", "username": key.name, "roles": roles,
                "district_code": None, "office_code": None, "api_key_id": key.api_key_id}
    raise HTTPException(status_code=401, detail="Unsupported authentication scheme.")


def require_record_scope(record, user):
    roles = set(user.get("roles", []))
    if "PROVINCIAL_ADMIN" in roles:
        return
    scoped = False
    if "DISTRICT_ADMIN" in roles:
        scoped = True
        if user.get("district_code") != record.district_code:
            raise HTTPException(status_code=403, detail="Record is outside your assigned district.")
    if roles & {"LOCAL_GOV_ADMIN", "REGISTRAR", "AUDITOR"}:
        scoped = True
        if user.get("office_code") != record.local_government_code:
            raise HTTPException(status_code=403, detail="Record is outside your assigned office.")
    if not scoped:
        raise HTTPException(status_code=403, detail="Your role does not grant access to civil records.")

TRANSITIONS = {
    ("SUBMITTED", "START_REVIEW"): "UNDER_REVIEW",
    ("UNDER_REVIEW", "APPROVE"): "APPROVED",
    ("UNDER_REVIEW", "REJECT"): "REJECTED",
    ("APPROVED", "ISSUE_CERTIFICATE"): "CERTIFICATE_ISSUED",
}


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
        # The office directory must exist before bootstrap jurisdiction is validated.
        bootstrap_users(db)
    yield


app = FastAPI(
    title="Balochistan Civil and Local/Domicile Certificate Services (Synthetic)",
    version="0.3.0",
    description=(
        "Birth, death, marriage and Local/Domicile certificate workflow demonstrator. "
        "Synthetic data only; not an official government service. No real certificates "
        "are issued. All application, record, history and workflow routes require the "
        "database-backed multi-role accounts, revocable role-scoped API keys and jurisdiction-scoped permissions. "
        "Do not expose this service publicly or use real personal data."
    ),
    lifespan=lifespan,
)


@app.get("/xroad/openapi.json", include_in_schema=False)
def xroad_openapi_description():
    return JSONResponse(content=BALOCHISTAN_CIVIL_XROAD_OPENAPI)


@app.post("/auth/token", response_model=CivilAuthTokenOut, tags=["authentication"])
def login(payload: CivilAuthLogin, db: Session = Depends(get_db)):
    if OIDC_REQUIRED:
        raise HTTPException(status_code=410, detail="Local password login is disabled; authenticate with the Pakistan X-Road OIDC provider.")
    maximum, window_seconds, lockout_seconds = login_throttle_settings()
    now = datetime.now(timezone.utc)
    username_key = payload.username.strip().casefold()
    check_login_lockout(db, username_key, now)
    user = db.scalar(select(CivilUser).where(CivilUser.username == payload.username))
    credentials = ({"password_salt": user.password_salt, "password_hash": user.password_hash}
                   if user is not None and user.is_active
                   else {"password_salt": "00" * 16, "password_hash": "00" * 32})
    password_valid = verify_password(payload.password, credentials)
    if user is None or not user.is_active or not password_valid:
        attempt = record_login_failure(db, username_key, now, maximum, window_seconds, lockout_seconds)
        if attempt.locked_until is not None and utc_datetime(attempt.locked_until) > now:
            remaining = max(1, int((utc_datetime(attempt.locked_until) - now).total_seconds() + 0.999))
            raise HTTPException(status_code=429, detail="Too many failed login attempts. Try again later.",
                                headers={"Retry-After": str(remaining)})
        raise HTTPException(status_code=401, detail="Invalid username or password.")
    db.query(CivilLoginThrottle).filter_by(username_key=username_key).delete()
    db.commit()
    roles = list(db.scalars(select(CivilUserRole.role).where(CivilUserRole.user_id == user.user_id)))
    if not roles:
        raise HTTPException(status_code=403, detail="User has no assigned roles.")
    try:
        ttl = int(os.getenv("BALOCHISTAN_CIVIL_ACCESS_TOKEN_TTL_SECONDS", "900"))
        if not 60 <= ttl <= 3600:
            raise ValueError
        token = issue_access_token({
            "user_id": user.user_id, "subject": user.subject, "roles": roles,
            "district_code": user.district_code, "office_code": user.office_code,
        }, ttl_seconds=ttl)
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=503, detail="Authentication signing configuration is invalid.") from exc
    return CivilAuthTokenOut(access_token=token, expires_in=ttl)


@app.get("/api/v1/admin/me", tags=["administration"])
def admin_me(user: dict = Depends(authenticated_user)):
    return {key: user.get(key) for key in ("subject", "username", "roles", "district_code", "office_code")}


@app.get("/api/v1/admin/users", response_model=list[CivilUserOut], tags=["administration"])
def list_users(user: dict = Depends(authenticated_user), db: Session = Depends(get_db)):
    if not has_role(user, "SYSTEM_ADMINISTRATOR"):
        raise HTTPException(status_code=403, detail="System Administrator role required.")
    output = []
    for account in db.scalars(select(CivilUser).order_by(CivilUser.username)):
        roles = list(db.scalars(select(CivilUserRole.role).where(CivilUserRole.user_id == account.user_id)))
        output.append(CivilUserOut(
            user_id=account.user_id, username=account.username, subject=account.subject,
            roles=roles, is_active=account.is_active, district_code=account.district_code,
            office_code=account.office_code,
        ))
    return output


@app.post("/api/v1/admin/users", response_model=CivilUserOut, status_code=201, tags=["administration"])
def create_user(payload: CivilUserCreate, actor: dict = Depends(authenticated_user), db: Session = Depends(get_db)):
    if not has_role(actor, "SYSTEM_ADMINISTRATOR"):
        raise HTTPException(status_code=403, detail="System Administrator role required.")
    if db.scalar(select(CivilUser).where(CivilUser.username == payload.username)) or db.scalar(select(CivilUser).where(CivilUser.subject == payload.subject)):
        raise HTTPException(status_code=409, detail="Username or subject already exists.")
    roles = sorted(set(payload.roles))
    district_code, office_code = validate_user_scope(db, roles, payload.district_code, payload.office_code)
    try:
        password = hash_password(payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    account = CivilUser(
        user_id=str(uuid4()), username=payload.username, subject=payload.subject,
        password_salt=password["password_salt"], password_hash=password["password_hash"],
        is_active=True, district_code=district_code, office_code=office_code,
    )
    db.add(account)
    db.flush()
    db.add_all([CivilUserRole(user_id=account.user_id, role=role) for role in roles])
    security_event(db, actor["subject"], "USER_CREATED", account.username, ",".join(roles))
    db.commit()
    return CivilUserOut(user_id=account.user_id, username=account.username, subject=account.subject,
        roles=roles, is_active=account.is_active, district_code=account.district_code, office_code=account.office_code)


@app.put("/api/v1/admin/users/{user_id}/roles", response_model=CivilUserOut, tags=["administration"])
def update_user_roles(user_id: str, payload: CivilUserRolesUpdate, actor: dict = Depends(authenticated_user), db: Session = Depends(get_db)):
    if not has_role(actor, "SYSTEM_ADMINISTRATOR"):
        raise HTTPException(status_code=403, detail="System Administrator role required.")
    account = db.get(CivilUser, user_id)
    if account is None:
        raise HTTPException(status_code=404, detail="User not found.")
    roles = sorted(set(payload.roles))
    district_code, office_code = validate_user_scope(db, roles, account.district_code, account.office_code)
    account.district_code, account.office_code = district_code, office_code
    db.query(CivilUserRole).filter_by(user_id=user_id).delete()
    db.add_all([CivilUserRole(user_id=user_id, role=role) for role in roles])
    security_event(db, actor["subject"], "USER_ROLES_CHANGED", account.username, ",".join(roles))
    db.commit()
    return CivilUserOut(user_id=account.user_id, username=account.username, subject=account.subject,
        roles=roles, is_active=account.is_active, district_code=account.district_code, office_code=account.office_code)


@app.patch("/api/v1/admin/users/{user_id}/status", response_model=CivilUserOut, tags=["administration"])
def update_user_status(user_id: str, payload: CivilUserStatusUpdate, actor: dict = Depends(authenticated_user), db: Session = Depends(get_db)):
    if not has_role(actor, "SYSTEM_ADMINISTRATOR"):
        raise HTTPException(status_code=403, detail="System Administrator role required.")
    account = db.get(CivilUser, user_id)
    if account is None:
        raise HTTPException(status_code=404, detail="User not found.")
    if account.user_id == actor.get("user_id") and not payload.is_active:
        raise HTTPException(status_code=409, detail="Administrators cannot deactivate their own account.")
    account.is_active = payload.is_active
    security_event(db, actor["subject"], "USER_ACTIVATED" if payload.is_active else "USER_DEACTIVATED", account.username)
    db.commit()
    roles = list(db.scalars(select(CivilUserRole.role).where(CivilUserRole.user_id == account.user_id)))
    return CivilUserOut(user_id=account.user_id, username=account.username, subject=account.subject,
        roles=roles, is_active=account.is_active, district_code=account.district_code, office_code=account.office_code)


@app.post("/api/v1/admin/api-keys", response_model=CivilApiKeyCreated, status_code=201, tags=["administration"])
def create_api_key(payload: CivilApiKeyCreate, actor: dict = Depends(authenticated_user), db: Session = Depends(get_db)):
    if not has_role(actor, "SYSTEM_ADMINISTRATOR") or not actor.get("user_id"):
        raise HTTPException(status_code=403, detail="An authenticated System Administrator account is required.")
    raw_key = generate_api_key()
    record = CivilApiKey(
        api_key_id=str(uuid4()), name=payload.name, key_prefix=raw_key[:12],
        key_hash=hash_api_key(raw_key), created_by_user_id=actor["user_id"], is_active=True,
    )
    roles = sorted(set(payload.roles))
    db.add(record)
    db.flush()
    db.add_all([CivilApiKeyRole(api_key_id=record.api_key_id, role=role) for role in roles])
    security_event(db, actor["subject"], "API_KEY_CREATED", record.api_key_id, ",".join(roles))
    db.commit()
    return CivilApiKeyCreated(api_key_id=record.api_key_id, name=record.name, key=raw_key, roles=roles)


@app.get("/api/v1/admin/api-keys", response_model=list[CivilApiKeyOut], tags=["administration"])
def list_api_keys(actor: dict = Depends(authenticated_user), db: Session = Depends(get_db)):
    if not has_role(actor, "SYSTEM_ADMINISTRATOR", "SECURITY_OFFICER"):
        raise HTTPException(status_code=403, detail="System Administrator or Security Officer role required.")
    output = []
    for record in db.scalars(select(CivilApiKey).order_by(CivilApiKey.created_at.desc())):
        roles = list(db.scalars(select(CivilApiKeyRole.role).where(CivilApiKeyRole.api_key_id == record.api_key_id)))
        output.append(CivilApiKeyOut(
            api_key_id=record.api_key_id, name=record.name, key_prefix=record.key_prefix,
            roles=roles, is_active=record.is_active, created_at=record.created_at,
            revoked_at=record.revoked_at, last_used_at=record.last_used_at,
        ))
    return output


@app.put("/api/v1/admin/api-keys/{api_key_id}/roles", response_model=CivilApiKeyOut, tags=["administration"])
def update_api_key_roles(api_key_id: str, payload: CivilApiKeyRolesUpdate, actor: dict = Depends(authenticated_user), db: Session = Depends(get_db)):
    if not has_role(actor, "SYSTEM_ADMINISTRATOR", "SECURITY_OFFICER"):
        raise HTTPException(status_code=403, detail="System Administrator or Security Officer role required.")
    record = db.get(CivilApiKey, api_key_id)
    if record is None:
        raise HTTPException(status_code=404, detail="API key not found.")
    if not record.is_active:
        raise HTTPException(status_code=409, detail="Revoked API keys cannot be modified.")
    db.query(CivilApiKeyRole).filter_by(api_key_id=api_key_id).delete()
    roles = sorted(set(payload.roles))
    db.add_all([CivilApiKeyRole(api_key_id=api_key_id, role=role) for role in roles])
    security_event(db, actor["subject"], "API_KEY_ROLES_CHANGED", api_key_id, ",".join(roles))
    db.commit()
    return CivilApiKeyOut(
        api_key_id=record.api_key_id, name=record.name, key_prefix=record.key_prefix,
        roles=roles, is_active=record.is_active, created_at=record.created_at,
        revoked_at=record.revoked_at, last_used_at=record.last_used_at,
    )


@app.get("/api/v1/admin/security-audit", tags=["administration"])
def list_security_audit(limit: int = Query(default=50, ge=1, le=200), actor: dict = Depends(authenticated_user), db: Session = Depends(get_db)):
    if not has_role(actor, "SYSTEM_ADMINISTRATOR", "SECURITY_OFFICER"):
        raise HTTPException(status_code=403, detail="System Administrator or Security Officer role required.")
    events = db.scalars(select(CivilSecurityAudit).order_by(CivilSecurityAudit.occurred_at.desc()).limit(limit))
    return [
        {"event_id": event.event_id, "actor": event.actor, "event_type": event.event_type,
         "target": event.target, "details": event.details, "occurred_at": event.occurred_at}
        for event in events
    ]


@app.delete("/api/v1/admin/api-keys/{api_key_id}", tags=["administration"])
def revoke_api_key(api_key_id: str, actor: dict = Depends(authenticated_user), db: Session = Depends(get_db)):
    if not has_role(actor, "SYSTEM_ADMINISTRATOR", "SECURITY_OFFICER"):
        raise HTTPException(status_code=403, detail="System Administrator or Security Officer role required.")
    record = db.get(CivilApiKey, api_key_id)
    if record is None:
        raise HTTPException(status_code=404, detail="API key not found.")
    record.is_active = False
    record.revoked_at = datetime.now(timezone.utc)
    security_event(db, actor["subject"], "API_KEY_REVOKED", api_key_id)
    db.commit()
    return {"status": "revoked", "api_key_id": api_key_id}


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
    _xroad_client: str | None = Depends(xroad_client_dependency),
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
def create_registration(payload: CivilRegistrationCreate, user: dict = Depends(authenticated_user), db: Session = Depends(get_db)):
    office = db.get(LocalGovernmentOffice, payload.local_government_code)
    if office is None:
        raise HTTPException(status_code=422, detail="Unknown local-government office code.")
    if not office.is_demo or office.data_classification != "SYNTHETIC":
        raise HTTPException(status_code=409, detail="This demonstrator accepts synthetic office records only.")
    if not has_role(user, "PROVINCIAL_ADMIN", "LOCAL_GOV_ADMIN", "REGISTRAR"):
        raise HTTPException(status_code=403, detail="Auditors have read-only access.")
    if has_role(user, "DISTRICT_ADMIN") and not has_role(user, "PROVINCIAL_ADMIN") and user.get("district_code") != office.district_code:
        raise HTTPException(status_code=403, detail="Office is outside your assigned district.")
    if has_role(user, "LOCAL_GOV_ADMIN", "REGISTRAR") and user.get("office_code") != office.office_code:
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
    user: dict = Depends(authenticated_user),
    db: Session = Depends(get_db),
):
    stmt = select(CivilRegistration).order_by(CivilRegistration.created_at.desc())
    if event_type:
        stmt = stmt.where(CivilRegistration.event_type == event_type)
    if status:
        stmt = stmt.where(CivilRegistration.status == status)
    if local_government_code:
        stmt = stmt.where(CivilRegistration.local_government_code == local_government_code)
    if has_role(user, "PROVINCIAL_ADMIN"):
        pass
    else:
        scoped = False
        if has_role(user, "DISTRICT_ADMIN") and user.get("district_code"):
            stmt = stmt.where(CivilRegistration.district_code == user.get("district_code"))
            scoped = True
        if has_role(user, "LOCAL_GOV_ADMIN", "REGISTRAR", "AUDITOR") and user.get("office_code"):
            stmt = stmt.where(CivilRegistration.local_government_code == user.get("office_code"))
            scoped = True
        if not scoped:
            stmt = stmt.where(CivilRegistration.registration_id == "__no_access__")
    return list(db.scalars(stmt.limit(limit)).all())


@app.get(
    "/api/v1/balochistan/civil-registrations/{registration_id}",
    response_model=CivilRegistrationOut,
    tags=["civil-registration"],
)
def get_registration(registration_id: str, user: dict = Depends(authenticated_user), db: Session = Depends(get_db)):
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
    user: dict = Depends(authenticated_user),
    db: Session = Depends(get_db),
):
    record = db.get(CivilRegistration, registration_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Civil registration record not found")
    require_record_scope(record, user)
    permissions = {"PROVINCIAL_ADMIN": {"START_REVIEW", "APPROVE", "REJECT", "ISSUE_CERTIFICATE"}, "DISTRICT_ADMIN": {"APPROVE", "REJECT"}, "LOCAL_GOV_ADMIN": {"APPROVE", "REJECT"}, "REGISTRAR": {"START_REVIEW", "ISSUE_CERTIFICATE"}, "AUDITOR": set()}
    allowed_actions = set().union(*(permissions.get(role, set()) for role in user.get("roles", [])))
    if payload.action not in allowed_actions:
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
def registration_history(registration_id: str, user: dict = Depends(authenticated_user), db: Session = Depends(get_db)):
    record = db.get(CivilRegistration, registration_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Civil registration record not found")
    require_record_scope(record, user)
    stmt = select(CivilRegistrationAudit).where(
        CivilRegistrationAudit.registration_id == registration_id
    ).order_by(CivilRegistrationAudit.occurred_at)
    return list(db.scalars(stmt).all())


# Register the separate Local/Domicile certificate router after core dependencies are defined.
from .balochistan_domicile import router as domicile_router
app.include_router(domicile_router)


# Restricted X-Road consumer operation for privacy-preserving HEC certificate checks.
from .balochistan_domicile_xroad import router as domicile_xroad_router
app.include_router(domicile_xroad_router)
