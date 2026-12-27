"""Balochistan digital stamp, affidavit and notary workflow (sandbox-first).

No fee rates are assumed. No payment is marked paid without a verified treasury
callback. No document is legally issued or notarized by this prototype.
"""
import base64
import hashlib
import hmac
import json
import os
import secrets
import struct
import time
from datetime import date, datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from enum import Enum
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from cryptography.fernet import Fernet, InvalidToken
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import Boolean, DateTime, Integer, String, Text, create_engine, select, or_, inspect as sqlalchemy_inspect, text as sql_text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker, Session
from sqlalchemy.exc import IntegrityError

DATABASE_URL = os.getenv("BALOCHISTAN_STAMP_DATABASE_URL", "sqlite:///./balochistan_stamp_sandbox.db")
CONNECT_ARGS = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=CONNECT_ARGS, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
TREASURY_WEBHOOK_SECRET = os.getenv("BALOCHISTAN_TREASURY_WEBHOOK_SECRET", "")
PAKISTAN_TZ = ZoneInfo("Asia/Karachi")


def pakistan_today() -> date:
    """Return the civil date used by provincial fee notifications."""
    return datetime.now(PAKISTAN_TZ).date()


class Base(DeclarativeBase):
    pass


class ServiceType(str, Enum):
    stamp_paper = "STAMP_PAPER"
    affidavit = "AFFIDAVIT"
    notarization = "NOTARIZATION"


class ApplicationStatus(str, Enum):
    draft = "DRAFT"
    submitted = "SUBMITTED"
    fee_due = "FEE_DUE"
    payment_pending = "PAYMENT_PENDING"
    paid = "PAID"
    under_review = "UNDER_REVIEW"
    appointment_requested = "APPOINTMENT_REQUESTED"
    approved = "APPROVED"
    issued = "ISSUED"
    rejected = "REJECTED"
    cancelled = "CANCELLED"


class FeeSchedule(Base):
    __tablename__ = "stamp_fee_schedules"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    service_type: Mapped[str] = mapped_column(String(30), index=True)
    instrument_code: Mapped[str] = mapped_column(String(80), index=True)
    description: Mapped[str] = mapped_column(String(240))
    amount_paisa: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), default="PKR")
    effective_from: Mapped[str] = mapped_column(String(10))
    effective_to: Mapped[str | None] = mapped_column(String(10), nullable=True)
    authority_reference: Mapped[str] = mapped_column(String(160))
    approved_by: Mapped[str] = mapped_column(String(120))
    active: Mapped[bool] = mapped_column(Boolean, default=False)


class Application(Base):
    __tablename__ = "stamp_applications"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reference: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    service_type: Mapped[str] = mapped_column(String(30), index=True)
    instrument_code: Mapped[str] = mapped_column(String(80))
    district: Mapped[str] = mapped_column(String(80))
    applicant_ref: Mapped[str] = mapped_column(String(120))
    applicant_name: Mapped[str] = mapped_column(String(160))
    contact: Mapped[str] = mapped_column(String(120))
    purpose: Mapped[str] = mapped_column(String(240))
    document_text: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default=ApplicationStatus.draft.value)
    fee_paisa: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fee_schedule_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    payment_reference: Mapped[str | None] = mapped_column(String(120), nullable=True, unique=True)
    treasury_receipt: Mapped[str | None] = mapped_column(String(120), nullable=True, unique=True)
    appointment_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
    appointment_location: Mapped[str | None] = mapped_column(String(200), nullable=True)
    issued_document_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class AuditEvent(Base):
    __tablename__ = "stamp_audit_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    application_ref: Mapped[str] = mapped_column(String(32), index=True)
    event: Mapped[str] = mapped_column(String(60))
    actor_ref: Mapped[str] = mapped_column(String(120))
    detail: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    previous_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    event_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)



class OfficerAccount(Base):
    __tablename__ = "stamp_officer_accounts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(160))
    password_hash: Mapped[str] = mapped_column(String(256))
    role: Mapped[str] = mapped_column(String(40), index=True)
    district: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    mfa_secret_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, default=False)


class OfficerSession(Base):
    __tablename__ = "stamp_officer_sessions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    officer_id: Mapped[int] = mapped_column(Integer, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class OfficerLogin(BaseModel):
    username: str = Field(min_length=3, max_length=80)
    password: str = Field(min_length=1, max_length=256)
    totp_code: str | None = Field(default=None, pattern=r"^\\d{6}$")


class OfficerMfaCode(BaseModel):
    totp_code: str = Field(pattern=r"^\\d{6}$")


class OfficerBootstrap(BaseModel):
    username: str = Field(min_length=3, max_length=80, pattern=r"^[a-zA-Z0-9._-]+$")
    display_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=12, max_length=256)


class OfficerCreate(BaseModel):
    username: str = Field(min_length=3, max_length=80, pattern=r"^[a-zA-Z0-9._-]+$")
    display_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=12, max_length=256)
    role: str = Field(pattern=r"^(district_officer|reviewer|fee_manager|issuer)$")
    district: str | None = Field(default=None, min_length=2, max_length=80)


class ApplicationCreate(BaseModel):
    service_type: ServiceType
    instrument_code: str = Field(min_length=2, max_length=80)
    district: str = Field(min_length=2, max_length=80)
    applicant_ref: str = Field(min_length=3, max_length=120, description="Opaque identity-provider subject; do not submit CNIC")
    applicant_name: str = Field(min_length=2, max_length=160)
    contact: str = Field(min_length=5, max_length=120)
    purpose: str = Field(min_length=5, max_length=240)
    document_text: str = Field(min_length=10, max_length=12000)


class FeeScheduleCreate(BaseModel):
    service_type: ServiceType
    instrument_code: str = Field(min_length=2, max_length=80)
    description: str = Field(min_length=5, max_length=240)
    amount_paisa: int = Field(gt=0)
    effective_from: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    effective_to: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    authority_reference: str = Field(min_length=3, max_length=160)
    approved_by: str = Field(min_length=3, max_length=120)


    @field_validator("effective_from", "effective_to")
    @classmethod
    def validate_calendar_date(cls, value):
        if value is not None:
            try:
                date.fromisoformat(value)
            except ValueError as exc:
                raise ValueError("must be a real calendar date in YYYY-MM-DD format") from exc
        return value

class AppointmentCreate(BaseModel):
    appointment_at: str = Field(min_length=20, max_length=40, description="ISO 8601 date/time with an explicit UTC offset")
    appointment_location: str = Field(min_length=3, max_length=200)

    @field_validator("appointment_at")
    @classmethod
    def validate_future_timezone_aware_datetime(cls, value: str) -> str:
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("must be a valid ISO 8601 date/time") from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError("must include an explicit UTC offset, such as +05:00")
        if parsed.astimezone(timezone.utc) <= datetime.now(timezone.utc):
            raise ValueError("appointment must be in the future")
        return value


class TreasuryPaymentEvent(BaseModel):
    application_reference: str
    payment_reference: str
    treasury_receipt: str
    amount_paisa: int = Field(gt=0)
    currency: str = Field(default="PKR", min_length=3, max_length=3)
    result: str


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


app = FastAPI(
    title="Balochistan Digital Stamp & Notarial Services (Sandbox)",
    version="0.1.0",
    description="Sandbox workflow only. Official treasury rates, payment rails, officer authorization and legal issuance are not configured.",
)


AUDIT_GENESIS_HASH = "0" * 64


OFFICER_ROLES = {
    "provincial_admin": {"officers.manage", "applications.audit", "applications.review", "fee_schedules.write", "documents.issue", "mfa.enroll"},
    "district_officer": {"applications.audit", "applications.review", "mfa.enroll"},
    "reviewer": {"applications.review", "mfa.enroll"},
    "fee_manager": {"fee_schedules.write", "mfa.enroll"},
    "issuer": {"documents.issue", "mfa.enroll"},
}
PASSWORD_ITERATIONS = 310_000
OFFICER_SESSION_HOURS = 8
LOGIN_FAILURE_LIMIT = 5
LOGIN_WINDOW_MINUTES = 15
LOGIN_LOCKOUT_MINUTES = 15


def _password_hash(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS)
    return f"pbkdf2_sha256${PASSWORD_ITERATIONS}${salt.hex()}${digest.hex()}"


def _password_matches(password: str, encoded: str) -> bool:
    try:
        scheme, rounds, salt_hex, expected = encoded.split("$", 3)
        if scheme != "pbkdf2_sha256" or int(rounds) != PASSWORD_ITERATIONS:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(rounds)).hex()
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError):
        return False


def _mfa_fernet() -> Fernet:
    key = os.getenv("BALOCHISTAN_MFA_ENCRYPTION_KEY", "")
    if not key:
        raise HTTPException(503, "Officer MFA is unavailable until BALOCHISTAN_MFA_ENCRYPTION_KEY is configured")
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise HTTPException(503, "BALOCHISTAN_MFA_ENCRYPTION_KEY must be a valid Fernet key") from exc


def _totp_code(secret: str, at_time: int | None = None) -> str:
    padded = secret + "=" * ((8 - len(secret) % 8) % 8)
    key = base64.b32decode(padded, casefold=True)
    counter = int((time.time() if at_time is None else at_time) // 30)
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    binary = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{binary % 1_000_000:06d}"


def _verify_totp(secret: str, supplied: str | None, at_time: int | None = None) -> bool:
    if not supplied or not supplied.isdigit() or len(supplied) != 6:
        return False
    now = time.time() if at_time is None else at_time
    return any(hmac.compare_digest(_totp_code(secret, int(now) + offset * 30), supplied) for offset in (-1, 0, 1))


def _officer_mfa_secret(officer: OfficerAccount) -> str:
    if not officer.mfa_secret_enc:
        raise HTTPException(403, "MFA enrollment is required before officer access")
    try:
        return _mfa_fernet().decrypt(officer.mfa_secret_enc.encode("ascii")).decode("ascii")
    except (InvalidToken, UnicodeEncodeError) as exc:
        raise HTTPException(503, "Officer MFA secret cannot be decrypted; verify the configured encryption key") from exc


class OfficerLoginThrottle(Base):
    __tablename__ = "stamp_officer_login_throttles"
    client_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    failures: Mapped[int] = mapped_column(Integer, default=0)
    window_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


def _login_client_key(request: Request) -> str:
    address = request.client.host if request.client else "unknown"
    return hashlib.sha256(address.encode("utf-8")).hexdigest()


def _check_login_throttle(db: Session, client_key: str, now: datetime):
    attempt = db.get(OfficerLoginThrottle, client_key)
    if attempt is None:
        return
    locked_until = attempt.locked_until
    if locked_until is not None:
        if locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=timezone.utc)
        if locked_until > now:
            retry = max(1, int((locked_until - now).total_seconds()))
            raise HTTPException(429, "Too many failed officer login attempts; try again later", headers={"Retry-After": str(retry)})
    window_start = attempt.window_started_at
    if window_start.tzinfo is None:
        window_start = window_start.replace(tzinfo=timezone.utc)
    if now - window_start >= timedelta(minutes=LOGIN_WINDOW_MINUTES):
        attempt.failures = 0
        attempt.window_started_at = now
        attempt.locked_until = None
        db.commit()


def _record_login_failure(db: Session, client_key: str, now: datetime):
    attempt = db.get(OfficerLoginThrottle, client_key)
    if attempt is None:
        attempt = OfficerLoginThrottle(client_key=client_key, failures=0, window_started_at=now)
        db.add(attempt)
    window_start = attempt.window_started_at
    if window_start.tzinfo is None:
        window_start = window_start.replace(tzinfo=timezone.utc)
    if now - window_start >= timedelta(minutes=LOGIN_WINDOW_MINUTES):
        attempt.failures = 0
        attempt.window_started_at = now
    attempt.failures += 1
    if attempt.failures >= LOGIN_FAILURE_LIMIT:
        attempt.locked_until = now + timedelta(minutes=LOGIN_LOCKOUT_MINUTES)
    db.commit()
    if attempt.locked_until is not None:
        raise HTTPException(429, "Too many failed officer login attempts; try again later", headers={"Retry-After": str(LOGIN_LOCKOUT_MINUTES * 60)})


def require_permission(permission: str):
    def dependency(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
        scheme, _, token = (authorization or "").partition(" ")
        if scheme.lower() != "bearer" or not token:
            raise HTTPException(401, "A valid officer bearer session is required")
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        session = db.scalar(select(OfficerSession).where(OfficerSession.token_hash == token_hash))
        now = datetime.now(timezone.utc)
        if session is None or session.revoked_at is not None:
            raise HTTPException(401, "Officer session is invalid or revoked")
        expires = session.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if expires <= now:
            raise HTTPException(401, "Officer session has expired")
        officer = db.get(OfficerAccount, session.officer_id)
        if officer is None or not officer.active or officer.revoked_at is not None:
            raise HTTPException(401, "Officer account is inactive or revoked")
        if permission == "mfa.enroll":
            if officer.mfa_enabled:
                raise HTTPException(409, "Officer MFA is already enabled")
        elif not officer.mfa_enabled:
            raise HTTPException(403, "MFA enrollment is required before officer access")
        if permission not in OFFICER_ROLES.get(officer.role, set()) and permission != "mfa.enroll":
            raise HTTPException(403, "Officer role does not permit this action")
        return officer
    return dependency


def enforce_district_scope(officer: OfficerAccount, record: Application):
    if officer.role not in ("provincial_admin", "reviewer") and officer.district != record.district:
        raise HTTPException(403, "Officer is not authorized for this district")


@app.post("/api/v1/balochistan/stamp-services/officers/bootstrap", status_code=201)
def bootstrap_officer(payload: OfficerBootstrap, x_bootstrap_secret: str | None = Header(default=None), db: Session = Depends(get_db)):
    configured = os.getenv("BALOCHISTAN_OFFICER_BOOTSTRAP_SECRET", "")
    if not configured:
        raise HTTPException(503, "Officer bootstrap is disabled until BALOCHISTAN_OFFICER_BOOTSTRAP_SECRET is configured")
    if not x_bootstrap_secret or not hmac.compare_digest(configured, x_bootstrap_secret):
        raise HTTPException(401, "Invalid bootstrap credential")
    if db.scalar(select(OfficerAccount.id).limit(1)) is not None:
        raise HTTPException(409, "Officer bootstrap has already been completed")
    account = OfficerAccount(username=payload.username.lower(), display_name=payload.display_name,
        password_hash=_password_hash(payload.password), role="provincial_admin", district=None, active=True)
    db.add(account)
    db.commit()
    return {"username": account.username, "role": account.role, "active": account.active}


@app.post("/api/v1/balochistan/stamp-services/officers", status_code=201)
def create_officer(payload: OfficerCreate, actor: OfficerAccount = Depends(require_permission("officers.manage")), db: Session = Depends(get_db)):
    if payload.role == "district_officer" and not payload.district:
        raise HTTPException(422, "A district is required for district officers")
    if payload.role != "district_officer" and payload.district:
        raise HTTPException(422, "District scope is only valid for district_officer accounts")
    if db.scalar(select(OfficerAccount.id).where(OfficerAccount.username == payload.username.lower())) is not None:
        raise HTTPException(409, "Officer username already exists")
    account = OfficerAccount(username=payload.username.lower(), display_name=payload.display_name,
        password_hash=_password_hash(payload.password), role=payload.role, district=payload.district, active=True)
    db.add(account)
    db.commit()
    return {"username": account.username, "display_name": account.display_name, "role": account.role,
        "district": account.district, "active": account.active}


@app.get("/api/v1/balochistan/stamp-services/officers")
def list_officers(actor: OfficerAccount = Depends(require_permission("officers.manage")), db: Session = Depends(get_db)):
    accounts = db.scalars(select(OfficerAccount).order_by(OfficerAccount.username)).all()
    return {"officers": [{"username": x.username, "display_name": x.display_name, "role": x.role,
        "district": x.district, "active": x.active, "created_at": x.created_at} for x in accounts]}


@app.delete("/api/v1/balochistan/stamp-services/officers/{username}")
def revoke_officer(username: str, actor: OfficerAccount = Depends(require_permission("officers.manage")), db: Session = Depends(get_db)):
    account = db.scalar(select(OfficerAccount).where(OfficerAccount.username == username.lower()))
    if account is None:
        raise HTTPException(404, "Officer account not found")
    if account.id == actor.id:
        raise HTTPException(409, "Administrators cannot revoke their own account")
    account.active = False
    account.revoked_at = datetime.now(timezone.utc)
    sessions = db.scalars(select(OfficerSession).where(OfficerSession.officer_id == account.id, OfficerSession.revoked_at.is_(None))).all()
    for item in sessions:
        item.revoked_at = datetime.now(timezone.utc)
    db.commit()
    return {"username": account.username, "active": False, "revoked_sessions": len(sessions)}


@app.post("/api/v1/balochistan/stamp-services/officer-session")
def officer_login(payload: OfficerLogin, request: Request, db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    client_key = _login_client_key(request)
    _check_login_throttle(db, client_key, now)
    account = db.scalar(select(OfficerAccount).where(OfficerAccount.username == payload.username.lower()))
    encoded_hash = account.password_hash if account is not None else _password_hash("invalid-officer-login-placeholder")
    password_ok = _password_matches(payload.password, encoded_hash)
    account_ok = account is not None and account.active and account.revoked_at is None
    mfa_ok = True
    if account_ok and account.mfa_enabled:
        mfa_ok = _verify_totp(_officer_mfa_secret(account), payload.totp_code)
    if not (password_ok and account_ok and mfa_ok):
        _record_login_failure(db, client_key, now)
        raise HTTPException(401, "Invalid officer credentials or authenticator code")
    attempt = db.get(OfficerLoginThrottle, client_key)
    if attempt is not None:
        db.delete(attempt)
    token = secrets.token_urlsafe(32)
    expires = now + timedelta(hours=OFFICER_SESSION_HOURS)
    db.add(OfficerSession(officer_id=account.id, token_hash=hashlib.sha256(token.encode("utf-8")).hexdigest(), expires_at=expires))
    db.commit()
    return {"access_token": token, "token_type": "bearer", "expires_at": expires,
        "mfa_enrollment_required": not account.mfa_enabled,
        "officer": {"username": account.username, "display_name": account.display_name, "role": account.role, "district": account.district}}


@app.post("/api/v1/balochistan/stamp-services/officer-mfa/setup")
def officer_mfa_setup(actor: OfficerAccount = Depends(require_permission("mfa.enroll")), db: Session = Depends(get_db)):
    secret = base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")
    actor.mfa_secret_enc = _mfa_fernet().encrypt(secret.encode("ascii")).decode("ascii")
    actor.mfa_enabled = False
    db.commit()
    label = f"Balochistan Stamp Services:{actor.username}"
    issuer = "Balochistan Stamp Services"
    uri = f"otpauth://totp/{label}?secret={secret}&issuer={issuer}&algorithm=SHA1&digits=6&period=30"
    return {"secret": secret, "otpauth_uri": uri, "message": "Scan this secret in an authenticator app; it is shown only during setup."}


@app.post("/api/v1/balochistan/stamp-services/officer-mfa/confirm")
def officer_mfa_confirm(payload: OfficerMfaCode, actor: OfficerAccount = Depends(require_permission("mfa.enroll")), db: Session = Depends(get_db)):
    secret = _officer_mfa_secret(actor)
    if not _verify_totp(secret, payload.totp_code):
        raise HTTPException(401, "Invalid authenticator code")
    actor.mfa_enabled = True
    db.commit()
    return {"mfa_enabled": True, "message": "Authenticator MFA is enabled for this officer."}


@app.delete("/api/v1/balochistan/stamp-services/officer-session")
def officer_logout(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "A valid officer bearer session is required")
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    session = db.scalar(select(OfficerSession).where(OfficerSession.token_hash == token_hash))
    if session is None or session.revoked_at is not None:
        raise HTTPException(401, "Officer session is invalid or revoked")
    session.revoked_at = datetime.now(timezone.utc)
    db.commit()
    return {"revoked": True}




def _audit_timestamp(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def _audit_hash_payload(
    application_ref: str, event: str, actor_ref: str, detail: str,
    created_at: datetime, previous_hash: str,
) -> str:
    canonical = json.dumps({
        "application_ref": application_ref,
        "event": event,
        "actor_ref": actor_ref,
        "detail": json.loads(detail),
        "created_at": _audit_timestamp(created_at),
        "previous_hash": previous_hash,
    }, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@app.on_event("startup")
def startup():
    Base.metadata.create_all(bind=engine)
    # Additive compatibility migration for sandbox databases created before hash chaining and MFA.
    officer_columns = {item["name"] for item in sqlalchemy_inspect(engine).get_columns("stamp_officer_accounts")}
    with engine.begin() as connection:
        if "mfa_secret_enc" not in officer_columns:
            connection.execute(sql_text("ALTER TABLE stamp_officer_accounts ADD COLUMN mfa_secret_enc TEXT"))
        if "mfa_enabled" not in officer_columns:
            connection.execute(sql_text("ALTER TABLE stamp_officer_accounts ADD COLUMN mfa_enabled BOOLEAN NOT NULL DEFAULT 0"))
    columns = {item["name"] for item in sqlalchemy_inspect(engine).get_columns("stamp_audit_events")}
    with engine.begin() as connection:
        if "previous_hash" not in columns:
            connection.execute(sql_text("ALTER TABLE stamp_audit_events ADD COLUMN previous_hash VARCHAR(64)"))
        if "event_hash" not in columns:
            connection.execute(sql_text("ALTER TABLE stamp_audit_events ADD COLUMN event_hash VARCHAR(64)"))


def audit(db: Session, ref: str, event: str, actor: str, detail: dict[str, Any] | None = None):
    previous = db.scalar(
        select(AuditEvent).where(AuditEvent.application_ref == ref)
        .order_by(AuditEvent.id.desc()).limit(1)
    )
    previous_hash = previous.event_hash if previous and previous.event_hash else AUDIT_GENESIS_HASH
    created_at = datetime.now(timezone.utc)
    detail_json = json.dumps(detail or {}, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    event_hash = _audit_hash_payload(ref, event, actor, detail_json, created_at, previous_hash)
    db.add(AuditEvent(
        application_ref=ref, event=event, actor_ref=actor, detail=detail_json,
        created_at=created_at, previous_hash=previous_hash, event_hash=event_hash,
    ))


def verify_audit_chain(events: list[AuditEvent]) -> dict[str, Any]:
    expected_previous = AUDIT_GENESIS_HASH
    verified = 0
    legacy_unhashed = 0
    for item in events:
        if not item.event_hash or not item.previous_hash:
            legacy_unhashed += 1
            continue
        if item.previous_hash != expected_previous:
            return {"valid": False, "verified_events": verified, "legacy_unhashed_events": legacy_unhashed,
                    "failed_event_id": item.id}
        expected_hash = _audit_hash_payload(
            item.application_ref, item.event, item.actor_ref, item.detail,
            item.created_at, item.previous_hash,
        )
        if not hmac.compare_digest(expected_hash, item.event_hash):
            return {"valid": False, "verified_events": verified, "legacy_unhashed_events": legacy_unhashed,
                    "failed_event_id": item.id}
        expected_previous = item.event_hash
        verified += 1
    return {
        "valid": legacy_unhashed == 0,
        "status": "VALID" if legacy_unhashed == 0 else "LEGACY_EVENTS_UNSEALED",
        "verified_events": verified,
        "legacy_unhashed_events": legacy_unhashed,
        "failed_event_id": None,
    }




@app.get("/health")
def health():
    return {"status": "ok", "service": "balochistan-digital-stamp-services", "mode": "SANDBOX", "data_classification": "DEMO"}


@app.get("/api/v1/balochistan/stamp-services/catalogue")
def catalogue(db: Session = Depends(get_db)):
    today = pakistan_today().isoformat()
    schedules = db.scalars(select(FeeSchedule).where(
        FeeSchedule.active.is_(True),
        FeeSchedule.effective_from <= today,
        (FeeSchedule.effective_to.is_(None) | (FeeSchedule.effective_to >= today)),
    ).order_by(FeeSchedule.service_type, FeeSchedule.instrument_code)).all()
    return {
        "province": "Balochistan",
        "currency": "PKR",
        "fee_status": "OFFICIAL_SCHEDULE_NOT_CONFIGURED" if not schedules else "CONFIGURED",
        "notice": "No statutory fee is assumed. Confirm current Balochistan Board of Revenue / provincial treasury notifications before collecting payment.",
        "services": [{"service_type": x.service_type, "instrument_code": x.instrument_code, "description": x.description, "amount_paisa": x.amount_paisa, "currency": x.currency, "effective_from": x.effective_from, "effective_to": x.effective_to, "authority_reference": x.authority_reference} for x in schedules],
        "capabilities": {"online_application": True, "treasury_payment": False, "e_stamp_issuance": False, "notary_appointment_request": True, "legally_valid_remote_notarization": False},
    }


@app.post("/api/v1/balochistan/stamp-services/fee-schedules", status_code=201)
def create_fee_schedule(payload: FeeScheduleCreate, officer: OfficerAccount = Depends(require_permission("fee_schedules.write")), db: Session = Depends(get_db)):
    start = date.fromisoformat(payload.effective_from)
    end = date.fromisoformat(payload.effective_to) if payload.effective_to else None
    if end is not None and end < start:
        raise HTTPException(422, "effective_to must be on or after effective_from")
    existing = db.scalars(select(FeeSchedule).where(
        FeeSchedule.service_type == payload.service_type.value,
        FeeSchedule.instrument_code == payload.instrument_code,
        FeeSchedule.active.is_(True),
    )).all()
    for item in existing:
        item_start = date.fromisoformat(item.effective_from)
        item_end = date.fromisoformat(item.effective_to) if item.effective_to else None
        overlaps = (end is None or item_start <= end) and (item_end is None or item_end >= start)
        if overlaps:
            raise HTTPException(409, "Fee schedule dates overlap an existing active schedule for this instrument")
    schedule = FeeSchedule(
        service_type=payload.service_type.value, instrument_code=payload.instrument_code,
        description=payload.description, amount_paisa=payload.amount_paisa, currency="PKR",
        effective_from=payload.effective_from, effective_to=payload.effective_to,
        authority_reference=payload.authority_reference, approved_by=payload.approved_by, active=True,
    )
    db.add(schedule)
    db.commit()
    return {"id": schedule.id, "service_type": schedule.service_type, "instrument_code": schedule.instrument_code,
            "amount_paisa": schedule.amount_paisa, "currency": schedule.currency, "active": schedule.active}


@app.post("/api/v1/balochistan/stamp-services/applications", status_code=201)
def create_application(payload: ApplicationCreate, db: Session = Depends(get_db)):
    if payload.service_type == ServiceType.notarization and not payload.document_text.strip():
        raise HTTPException(422, "A document draft is required for a notary appointment")
    ref = "BST-" + secrets.token_urlsafe(20)
    app_record = Application(
        reference=ref, service_type=payload.service_type.value, instrument_code=payload.instrument_code,
        district=payload.district, applicant_ref=payload.applicant_ref, applicant_name=payload.applicant_name,
        contact=payload.contact, purpose=payload.purpose, document_text=payload.document_text,
        status=ApplicationStatus.draft.value,
    )
    db.add(app_record)
    audit(db, ref, "APPLICATION_CREATED", payload.applicant_ref, {"service_type": payload.service_type.value, "district": payload.district})
    db.commit()
    return {"reference": ref, "status": app_record.status, "next_step": "Submit for review; fee is quoted only after an authorized current provincial schedule is configured."}


@app.get("/api/v1/balochistan/stamp-services/applications/{reference}")
def get_application(reference: str, db: Session = Depends(get_db)):
    record = db.scalar(select(Application).where(Application.reference == reference))
    if record is None:
        raise HTTPException(404, "Application not found")
    return {
        "reference": record.reference, "service_type": record.service_type, "status": record.status,
        "fee_paisa": record.fee_paisa, "currency": "PKR",
        "created_at": record.created_at,
    }


@app.get("/api/v1/balochistan/stamp-services/applications/{reference}/audit")
def get_application_audit(
    reference: str,
    limit: int = Query(default=50, ge=1, le=100),
    officer: OfficerAccount = Depends(require_permission("applications.audit")),
    db: Session = Depends(get_db),
):
    record = db.scalar(select(Application).where(Application.reference == reference))
    if record is None:
        raise HTTPException(404, "Application not found")
    enforce_district_scope(officer, record)
    all_events = db.scalars(
        select(AuditEvent)
        .where(AuditEvent.application_ref == reference)
        .order_by(AuditEvent.id.asc())
    ).all()
    integrity = verify_audit_chain(all_events)
    ordered_events = all_events[-limit:]
    return {
        "reference": reference,
        "integrity": integrity,
        "events": [
            {
                "event": item.event,
                "actor_ref": item.actor_ref,
                "detail": json.loads(item.detail),
                "created_at": item.created_at,
                "previous_hash": item.previous_hash,
                "event_hash": item.event_hash,
            }
            for item in ordered_events
        ],
    }


@app.post("/api/v1/balochistan/stamp-services/applications/{reference}/submit")
def submit_application(reference: str, db: Session = Depends(get_db)):
    record = db.scalar(select(Application).where(Application.reference == reference))
    if record is None:
        raise HTTPException(404, "Application not found")
    if record.status != ApplicationStatus.draft.value:
        raise HTTPException(409, "Only draft applications can be submitted")
    today = pakistan_today().isoformat()
    schedule = db.scalar(select(FeeSchedule).where(
        FeeSchedule.active.is_(True), FeeSchedule.service_type == record.service_type,
        FeeSchedule.instrument_code == record.instrument_code,
        FeeSchedule.effective_from <= today,
        (FeeSchedule.effective_to.is_(None) | (FeeSchedule.effective_to >= today)),
    ))
    if schedule is None:
        record.status = ApplicationStatus.submitted.value
        next_step = "PROVINCIAL_FEE_SCHEDULE_REQUIRED"
    else:
        record.fee_schedule_id = schedule.id
        record.fee_paisa = schedule.amount_paisa
        record.status = ApplicationStatus.fee_due.value
        next_step = "TREASURY_PAYMENT_ADAPTER_REQUIRED"
    audit(db, reference, "APPLICATION_SUBMITTED", "APPLICANT", {"fee_schedule_id": schedule.id if schedule else None})
    db.commit()
    return {"reference": reference, "status": record.status, "next_step": next_step, "fee_paisa": record.fee_paisa, "currency": "PKR"}


@app.post("/api/v1/balochistan/stamp-services/applications/{reference}/payment-intent")
def create_payment_intent(reference: str, db: Session = Depends(get_db)):
    record = db.scalar(select(Application).where(Application.reference == reference))
    if record is None:
        raise HTTPException(404, "Application not found")
    if record.status != ApplicationStatus.fee_due.value or not record.fee_paisa:
        raise HTTPException(409, "A verified provincial fee schedule must be attached before payment")
    raise HTTPException(503, "Treasury payment integration is not configured. No payment has been requested or recorded.")


@app.post("/api/v1/balochistan/stamp-services/treasury/webhook")
async def treasury_webhook(request: Request, db: Session = Depends(get_db), x_treasury_signature: str | None = Header(default=None)):
    if not TREASURY_WEBHOOK_SECRET:
        raise HTTPException(503, "Treasury webhook is disabled until an authenticated treasury integration is configured")
    raw = await request.body()
    expected = hmac.new(TREASURY_WEBHOOK_SECRET.encode(), raw, hashlib.sha256).hexdigest()
    if not x_treasury_signature or not hmac.compare_digest(expected, x_treasury_signature):
        raise HTTPException(401, "Invalid treasury callback signature")
    try:
        event = TreasuryPaymentEvent.model_validate_json(raw)
    except Exception as exc:
        raise HTTPException(422, "Invalid treasury payment event") from exc
    record = db.scalar(select(Application).where(Application.reference == event.application_reference))
    if record is None:
        raise HTTPException(404, "Application not found")
    if event.result != "SUCCESS" or event.currency != "PKR" or event.amount_paisa != record.fee_paisa:
        raise HTTPException(409, "Treasury payment does not match the assessed fee")
    if record.status not in (ApplicationStatus.fee_due.value, ApplicationStatus.payment_pending.value):
        if (record.status == ApplicationStatus.paid.value
                and record.treasury_receipt == event.treasury_receipt
                and record.payment_reference == event.payment_reference):
            return {"status": record.status, "idempotent": True}
        raise HTTPException(409, "Application is not awaiting treasury payment or callback does not match the recorded payment")
    duplicate = db.scalar(select(Application).where(
        or_(Application.payment_reference == event.payment_reference,
            Application.treasury_receipt == event.treasury_receipt)
    ))
    if duplicate is not None:
        raise HTTPException(409, "Payment reference or treasury receipt has already been used")
    record.payment_reference = event.payment_reference
    record.treasury_receipt = event.treasury_receipt
    record.status = ApplicationStatus.paid.value
    audit(db, record.reference, "TREASURY_PAYMENT_CONFIRMED", "PROVINCIAL_TREASURY", {"receipt": event.treasury_receipt, "amount_paisa": event.amount_paisa})
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Payment reference or treasury receipt has already been recorded") from exc
    return {"reference": record.reference, "status": record.status, "treasury_receipt": record.treasury_receipt}


@app.post("/api/v1/balochistan/stamp-services/applications/{reference}/appointment")
def request_appointment(reference: str, payload: AppointmentCreate, db: Session = Depends(get_db)):
    record = db.scalar(select(Application).where(Application.reference == reference))
    if record is None:
        raise HTTPException(404, "Application not found")
    if record.service_type not in (ServiceType.affidavit.value, ServiceType.notarization.value):
        raise HTTPException(409, "Appointments are available only for affidavit and notarization workflows")
    if record.status not in (ApplicationStatus.submitted.value, ApplicationStatus.paid.value, ApplicationStatus.under_review.value):
        raise HTTPException(409, "Application must be submitted before requesting an appointment")
    record.appointment_at = payload.appointment_at
    record.appointment_location = payload.appointment_location
    record.status = ApplicationStatus.appointment_requested.value
    audit(db, reference, "NOTARY_APPOINTMENT_REQUESTED", record.applicant_ref, {"appointment_at": payload.appointment_at, "location": payload.appointment_location})
    db.commit()
    return {"reference": reference, "status": record.status, "notice": "Appointment request recorded. A licensed notary must verify identity, witness execution and apply the legally required seal/register entry. Booking is not notarization."}


@app.post("/api/v1/balochistan/stamp-services/applications/{reference}/officer-review")
def officer_review(reference: str, decision: str, officer: OfficerAccount = Depends(require_permission("applications.review")), db: Session = Depends(get_db)):
    record = db.scalar(select(Application).where(Application.reference == reference))
    if record is None:
        raise HTTPException(404, "Application not found")
    enforce_district_scope(officer, record)
    if decision not in ("APPROVE", "REJECT", "REVIEW"):
        raise HTTPException(422, "Decision must be APPROVE, REJECT or REVIEW")
    if decision == "APPROVE" and record.status not in (ApplicationStatus.paid.value, ApplicationStatus.appointment_requested.value):
        raise HTTPException(409, "Approval requires verified payment and, where applicable, the notary appointment workflow")
    record.status = {"APPROVE": ApplicationStatus.approved.value, "REJECT": ApplicationStatus.rejected.value, "REVIEW": ApplicationStatus.under_review.value}[decision]
    audit(db, reference, "OFFICER_" + decision, officer.username)
    db.commit()
    return {"reference": reference, "status": record.status}


@app.post("/api/v1/balochistan/stamp-services/applications/{reference}/issue")
def issue_document(reference: str, document_reference: str = Query(min_length=6, max_length=120), officer: OfficerAccount = Depends(require_permission("documents.issue")), db: Session = Depends(get_db)):
    record = db.scalar(select(Application).where(Application.reference == reference))
    if record is None:
        raise HTTPException(404, "Application not found")
    enforce_district_scope(officer, record)
    if record.status != ApplicationStatus.approved.value:
        raise HTTPException(409, "Only an approved application can be issued")
    if record.service_type == ServiceType.notarization.value:
        raise HTTPException(409, "Notarization cannot be self-issued by this workflow; licensed notary execution and register/seal verification must be integrated")
    if not record.treasury_receipt:
        raise HTTPException(409, "Verified provincial treasury receipt is required")
    record.issued_document_ref = document_reference
    record.status = ApplicationStatus.issued.value
    audit(db, reference, "DOCUMENT_ISSUED", officer.username, {"document_reference": document_reference})
    db.commit()
    return {"reference": reference, "status": record.status, "document_reference": document_reference}


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def portal():
    return HTMLResponse("""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Balochistan e-Stamp & Notary</title><style>
:root{font-family:Inter,system-ui,sans-serif;color:#172b24;background:#f3f6f3}body{margin:0}.hero{background:#123b2d;color:white;padding:34px max(22px,calc((100% - 980px)/2))}.hero small{color:#b9ddc9;letter-spacing:.12em;text-transform:uppercase}.wrap{max-width:980px;margin:24px auto;padding:0 18px}.notice{background:#fff5dc;border:1px solid #e8d39a;padding:14px;border-radius:12px;line-height:1.5}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px;margin-top:18px}.panel{background:white;border:1px solid #dce6df;border-radius:14px;padding:20px}label{display:block;font-size:13px;font-weight:650;margin:12px 0 5px}input,select,textarea{width:100%;box-sizing:border-box;border:1px solid #cbd8cf;border-radius:8px;padding:11px;font:inherit}textarea{min-height:110px}button{background:#176b4b;color:white;border:0;border-radius:9px;padding:12px 16px;font-weight:700;margin-top:14px;cursor:pointer}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f3f6f3;padding:12px;border-radius:8px}.muted{color:#64766d;font-size:13px}</style></head><body><header class="hero"><small>Government of Balochistan · Digital public services pilot</small><h1>e-Stamp, Affidavit & Notary</h1><p>One place to prepare documents, submit applications and request a notary appointment.</p></header><main class="wrap"><p class="notice"><b>Sandbox notice:</b> This is a prototype, not an official government service. No statutory fee rates or treasury payment gateway are configured. Do not enter real CNICs or sensitive documents. An appointment request is not a notarization; legal execution requires an authorized notary.</p><section class="grid"><div class="panel"><h2>Start an application</h2><form id="apply"><label>Service</label><select name="service_type"><option value="STAMP_PAPER">e-Stamp paper</option><option value="AFFIDAVIT">Affidavit</option><option value="NOTARIZATION">Notarization appointment</option></select><label>Instrument code (as notified)</label><input name="instrument_code" placeholder="e.g. to be configured" required><label>District</label><select name="district"><option>Quetta</option><option>Gwadar</option><option>Turbat</option><option>Khuzdar</option><option>Sibi</option><option>Other</option></select><label>Applicant name (demo only)</label><input name="applicant_name" required><label>Opaque identity reference (not CNIC)</label><input name="applicant_ref" placeholder="demo-subject-123" required><label>Contact (demo)</label><input name="contact" required><label>Purpose</label><input name="purpose" required><label>Document draft / affidavit text</label><textarea name="document_text" required></textarea><button>Create application</button></form><pre id="result" aria-live="polite">Your application reference will appear here.</pre><div id="next-actions" hidden><button id="submit-app" type="button">Submit application</button><div id="appointment-fields" hidden><label>Requested appointment date/time (ISO 8601)</label><input id="appointment-at" placeholder="2026-12-30T10:00:00+05:00"><label>Notary office / location</label><input id="appointment-location" placeholder="District notary office, Quetta"><button id="book-appointment" type="button">Request appointment</button></div></div></div><div class="panel"><h2>Fee schedule & service status</h2><p class="muted">Fees must be loaded from a current, approved Balochistan notification. This portal will not invent stamp duty.</p><button id="catalogue" type="button">Check fee schedule</button><pre id="fees">Loading status…</pre><h3>Track application</h3><label>Application reference</label><input id="ref" placeholder="BST-…"><button id="track" type="button">Track</button><pre id="tracking">No application selected.</pre></div></section></main><script>
const api='/api/v1/balochistan/stamp-services';let currentService='';const show=(id,v)=>document.getElementById(id).textContent=JSON.stringify(v,null,2);
async function loadFees(){try{const r=await fetch(api+'/catalogue');show('fees',await r.json())}catch(e){show('fees',{error:String(e)})}}
document.getElementById('catalogue').onclick=loadFees;loadFees();
document.getElementById('apply').onsubmit=async e=>{e.preventDefault();const data=Object.fromEntries(new FormData(e.target));try{let r=await fetch(api+'/applications',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});let v=await r.json();show('result',v);if(v.reference){document.getElementById('ref').value=v.reference;currentService=data.service_type;document.getElementById('next-actions').hidden=false;document.getElementById('appointment-fields').hidden=!['AFFIDAVIT','NOTARIZATION'].includes(currentService)}}catch(err){show('result',{error:String(err)})}};
document.getElementById('submit-app').onclick=async()=>{const ref=document.getElementById('ref').value.trim();try{const r=await fetch(api+'/applications/'+encodeURIComponent(ref)+'/submit',{method:'POST'});show('result',await r.json())}catch(e){show('result',{error:String(e)})}};
document.getElementById('book-appointment').onclick=async()=>{const ref=document.getElementById('ref').value.trim();const payload={appointment_at:document.getElementById('appointment-at').value,appointment_location:document.getElementById('appointment-location').value};try{const r=await fetch(api+'/applications/'+encodeURIComponent(ref)+'/appointment',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});show('result',await r.json())}catch(e){show('result',{error:String(e)})}};
document.getElementById('track').onclick=async()=>{const ref=document.getElementById('ref').value.trim();if(!ref)return;try{const r=await fetch(api+'/applications/'+encodeURIComponent(ref));show('tracking',await r.json())}catch(e){show('tracking',{error:String(e)})}};
</script></body></html>""")
