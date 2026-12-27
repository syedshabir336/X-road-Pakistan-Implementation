from contextlib import asynccontextmanager
import os
import json
from datetime import datetime, timezone
import uuid

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .centre_security import require_centre_staff, require_role
from .database import Base, engine, get_db
from .enrolment_schemas import EnrolmentAuditOut, EnrolmentCreate, EnrolmentDecision, EnrolmentOut
from .citizen_schemas import ActivationCodeOut, CitizenActivate, CitizenLogin, CitizenSessionOut, CitizenSelfOut, ProfileChangeCreate, CardRequestCreate, ServiceRequestOut, ServiceDecision
from .citizen_security import hash_password, verify_password, token_hash, new_token, require_citizen
OIDC_REQUIRED = os.getenv("OIDC_REQUIRED", "false").lower() == "true"
from .models import Citizen, EnrolmentApplication, EnrolmentAuditEvent, CitizenActivation, CitizenAccount, CitizenServiceRequest, CitizenServiceAuditEvent
from .schemas import CitizenOut, IdentityVerifyRequest, IdentityVerifyResponse
from .seed import seed_database
from .xroad_openapi import XROAD_OPENAPI
from .card_production import CardProduction, router as card_production_router
from .citizen_notifications import notify, router as citizen_notifications_router
from .family_relationships import router as family_relationships_router
from .fraud_detection import router as fraud_detection_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    with Session(engine) as db:
        seed_database(db)
    yield


app = FastAPI(
    title="Pakistan Digital Government — Synthetic NADRA Service",
    version="0.2.0",
    description=(
        "Independent citizen-led proof of concept using fictional identity data. "
        "Not sponsored by or affiliated with any government entity and not connected "
        "to official records."
    ),
    lifespan=lifespan,
)

app.include_router(card_production_router)
app.include_router(citizen_notifications_router)
app.include_router(family_relationships_router)
app.include_router(fraud_detection_router)


@app.get("/xroad/openapi.json", include_in_schema=False)
def xroad_openapi_description():
    """OpenAPI 3 description intended for import by the provider Security Server."""
    return JSONResponse(content=XROAD_OPENAPI)


@app.get("/health", tags=["operations"])
def health():
    return {"status": "ok", "service": "synthetic-nadra", "data_classification": "SYNTHETIC"}


@app.get("/health/ready", tags=["operations"])
def readiness(db: Session = Depends(get_db)):
    """Check that the API can reach its configured database."""
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database is not ready") from exc
    return {"status": "ready", "database": "reachable", "data_classification": "SYNTHETIC"}


@app.get("/api/v1/citizens", response_model=list[CitizenOut], tags=["citizens"])
def search_citizens(
    name: str | None = None,
    province: str | None = None,
    district: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    staff: dict = Depends(require_centre_staff),
    db: Session = Depends(get_db),
):
    require_role(staff, "NADRA_ADMIN")
    stmt = select(Citizen)
    if name:
        stmt = stmt.where(Citizen.full_name.ilike(f"%{name}%"))
    if province:
        stmt = stmt.where(Citizen.province.ilike(province))
    if district:
        stmt = stmt.where(Citizen.district.ilike(f"%{district}%"))
    return list(db.scalars(stmt.order_by(Citizen.citizen_id).limit(limit)).all())


@app.get("/api/v1/citizens/me", response_model=CitizenSelfOut, tags=["citizen-accounts"])
def citizen_self_profile(citizen_id: str = Depends(require_citizen), db: Session = Depends(get_db)):
    citizen = db.get(Citizen, citizen_id)
    if not citizen:
        raise HTTPException(status_code=404, detail="Citizen profile not found")
    return citizen


@app.get("/api/v1/citizens/{citizen_id}", response_model=CitizenOut, tags=["citizens"])
def get_citizen(citizen_id: str, staff: dict = Depends(require_centre_staff), db: Session = Depends(get_db)):
    require_role(staff, "NADRA_ADMIN")
    citizen = db.get(Citizen, citizen_id)
    if not citizen:
        raise HTTPException(status_code=404, detail="Synthetic citizen record not found")
    return citizen


@app.post("/api/v1/identity/verify", response_model=IdentityVerifyResponse, tags=["identity"])
def verify_identity(payload: IdentityVerifyRequest, db: Session = Depends(get_db)):
    # This endpoint verifies only identifiers in this local synthetic dataset.
    citizen = db.scalar(select(Citizen).where(Citizen.cnic == payload.cnic))
    if not citizen:
        return IdentityVerifyResponse(
            verified=False, identity_status="NOT_FOUND",
            message="Identifier not found in synthetic demonstration records.",
        )
    return IdentityVerifyResponse(
        verified=citizen.identity_status == "ACTIVE",
        citizen_id=citizen.citizen_id,
        identity_status=citizen.identity_status,
        message="Matched synthetic demonstration record.",
    )


@app.post("/api/v1/centres/enrolments", response_model=EnrolmentOut, status_code=201, tags=["centre-enrolment"])
def submit_enrolment(
    payload: EnrolmentCreate,
    staff: dict = Depends(require_centre_staff),
    db: Session = Depends(get_db),
):
    require_role(staff, "ENROLMENT_OFFICER", "CENTRE_SUPERVISOR", "NADRA_ADMIN")
    if db.scalar(select(Citizen).where(Citizen.cnic == payload.cnic)) or db.scalar(
        select(EnrolmentApplication).where(EnrolmentApplication.cnic == payload.cnic)
    ):
        raise HTTPException(status_code=409, detail="Synthetic identity identifier already exists")
    application = EnrolmentApplication(
        application_id=str(uuid.uuid4()), centre_id=staff["centre_id"], cnic=payload.cnic,
        full_name=payload.full_name, date_of_birth=payload.date_of_birth.isoformat(),
        gender=payload.gender, province=payload.province, district=payload.district,
        tehsil=payload.tehsil, present_address=payload.present_address,
        permanent_address=payload.permanent_address,
        family_id=payload.family_id or f"FAM-{uuid.uuid4().hex[:12].upper()}",
        status="PENDING", submitted_by=staff["staff_id"],
    )
    db.add(application)
    db.flush()
    db.add(EnrolmentAuditEvent(
        application_id=application.application_id, event_type="SUBMITTED",
        actor_id=staff["staff_id"], details=f"Submitted at centre {staff['centre_id']}",
    ))
    db.commit()
    db.refresh(application)
    return application


@app.get("/api/v1/centres/enrolments", response_model=list[EnrolmentOut], tags=["centre-enrolment"])
def list_centre_enrolments(
    status: str | None = Query(default=None, pattern="^(PENDING|APPROVED|REJECTED)$"),
    limit: int = Query(default=50, ge=1, le=100),
    staff: dict = Depends(require_centre_staff),
    db: Session = Depends(get_db),
):
    require_role(staff, "ENROLMENT_OFFICER", "CENTRE_SUPERVISOR", "NADRA_ADMIN")
    stmt = select(EnrolmentApplication).where(EnrolmentApplication.centre_id == staff["centre_id"])
    if status:
        stmt = stmt.where(EnrolmentApplication.status == status)
    return list(db.scalars(stmt.order_by(EnrolmentApplication.created_at.desc()).limit(limit)).all())


@app.get("/api/v1/centres/enrolments/{application_id}", response_model=EnrolmentOut, tags=["centre-enrolment"])
def get_centre_enrolment(
    application_id: str, staff: dict = Depends(require_centre_staff),
    db: Session = Depends(get_db),
):
    require_role(staff, "ENROLMENT_OFFICER", "CENTRE_SUPERVISOR", "NADRA_ADMIN")
    application = db.get(EnrolmentApplication, application_id)
    if not application or (application.centre_id != staff["centre_id"] and "NADRA_ADMIN" not in staff["roles"]):
        raise HTTPException(status_code=404, detail="Enrolment application not found")
    return application


@app.post("/api/v1/centres/enrolments/{application_id}/decision", response_model=EnrolmentOut, tags=["centre-enrolment"])
def decide_enrolment(
    application_id: str, payload: EnrolmentDecision,
    staff: dict = Depends(require_centre_staff), db: Session = Depends(get_db),
):
    require_role(staff, "CENTRE_SUPERVISOR", "NADRA_ADMIN")
    application = db.get(EnrolmentApplication, application_id)
    if not application or (application.centre_id != staff["centre_id"] and "NADRA_ADMIN" not in staff["roles"]):
        raise HTTPException(status_code=404, detail="Enrolment application not found")
    if application.status != "PENDING":
        raise HTTPException(status_code=409, detail="Only pending enrolments can be decided")
    if application.submitted_by == staff["staff_id"]:
        raise HTTPException(status_code=403, detail="A staff member cannot approve their own enrolment")

    application.reviewed_by = staff["staff_id"]
    application.decision_reason = payload.reason.strip()
    application.updated_at = datetime.now(timezone.utc)
    if payload.decision == "APPROVE":
        citizen_id = f"PK-SYN-{uuid.uuid4().hex[:12].upper()}"
        db.add(Citizen(
            citizen_id=citizen_id, cnic=application.cnic, full_name=application.full_name,
            date_of_birth=application.date_of_birth, gender=application.gender,
            province=application.province, district=application.district, tehsil=application.tehsil,
            present_address=application.present_address, permanent_address=application.permanent_address,
            identity_status="ACTIVE", family_id=application.family_id,
            data_classification="SYNTHETIC", is_seeded=False,
        ))
        application.citizen_id = citizen_id
        application.status = "APPROVED"
        event_type = "IDENTITY_CREATED"
    else:
        application.status = "REJECTED"
        event_type = "REJECTED"

    db.add(EnrolmentAuditEvent(
        application_id=application.application_id, event_type=event_type,
        actor_id=staff["staff_id"], details=payload.reason.strip(),
    ))
    db.commit()
    db.refresh(application)
    return application


@app.get("/api/v1/centres/enrolments/{application_id}/audit", response_model=list[EnrolmentAuditOut], tags=["centre-enrolment"])
def enrolment_audit(
    application_id: str, staff: dict = Depends(require_centre_staff),
    db: Session = Depends(get_db),
):
    require_role(staff, "CENTRE_SUPERVISOR", "NADRA_ADMIN")
    application = db.get(EnrolmentApplication, application_id)
    if not application or (application.centre_id != staff["centre_id"] and "NADRA_ADMIN" not in staff["roles"]):
        raise HTTPException(status_code=404, detail="Enrolment application not found")
    return list(db.scalars(
        select(EnrolmentAuditEvent).where(EnrolmentAuditEvent.application_id == application_id)
        .order_by(EnrolmentAuditEvent.event_id)
    ).all())



@app.post("/api/v1/centres/enrolments/{application_id}/activation-code", response_model=ActivationCodeOut, tags=["citizen-accounts"])
def issue_citizen_activation_code(application_id: str, staff: dict = Depends(require_centre_staff), db: Session = Depends(get_db)):
    require_role(staff, "CENTRE_SUPERVISOR", "NADRA_ADMIN")
    application = db.get(EnrolmentApplication, application_id)
    if not application or (application.centre_id != staff["centre_id"] and "NADRA_ADMIN" not in staff["roles"]):
        raise HTTPException(status_code=404, detail="Enrolment application not found")
    if application.status != "APPROVED" or not application.citizen_id:
        raise HTTPException(status_code=409, detail="Only approved identities can receive activation codes")
    if db.get(CitizenAccount, application.citizen_id):
        raise HTTPException(status_code=409, detail="Citizen account is already activated")
    now = datetime.now(timezone.utc)
    for previous in db.scalars(select(CitizenActivation).where(CitizenActivation.citizen_id == application.citizen_id, CitizenActivation.consumed_at.is_(None))).all():
        previous.consumed_at = now
    code = new_token()
    from datetime import timedelta
    db.add(CitizenActivation(activation_id=str(uuid.uuid4()), citizen_id=application.citizen_id, token_hash=token_hash(code), expires_at=now + timedelta(minutes=30), issued_by=staff["staff_id"]))
    db.add(EnrolmentAuditEvent(application_id=application.application_id, event_type="ACTIVATION_CODE_ISSUED", actor_id=staff["staff_id"], details="One-time activation code issued; raw code not stored"))
    db.commit()
    return ActivationCodeOut(citizen_id=application.citizen_id, activation_code=code, expires_in_seconds=1800)


@app.post("/api/v1/citizen-accounts/activate", response_model=CitizenSessionOut, tags=["citizen-accounts"])
def activate_citizen_account(payload: CitizenActivate, db: Session = Depends(get_db)):
    if OIDC_REQUIRED:
        raise HTTPException(status_code=410, detail="Citizen activation and sign-in are provisioned through the Pakistan X-Road OIDC identity service.")
    citizen = db.get(Citizen, payload.citizen_id)
    if not citizen or citizen.identity_status != "ACTIVE":
        raise HTTPException(status_code=400, detail="Activation could not be completed")
    if db.get(CitizenAccount, payload.citizen_id):
        raise HTTPException(status_code=409, detail="Citizen account is already activated")
    activation = db.scalar(select(CitizenActivation).where(CitizenActivation.citizen_id == payload.citizen_id, CitizenActivation.token_hash == token_hash(payload.activation_code), CitizenActivation.consumed_at.is_(None)).with_for_update())
    now = datetime.now(timezone.utc)
    if not activation or activation.expires_at.replace(tzinfo=timezone.utc) <= now:
        raise HTTPException(status_code=400, detail="Activation could not be completed")
    from datetime import timedelta
    activation.consumed_at = now
    session_token = new_token()
    db.add(CitizenAccount(citizen_id=payload.citizen_id, password_hash=hash_password(payload.password), session_token_hash=token_hash(session_token), session_expires_at=now + timedelta(minutes=30), last_login_at=now))
    db.commit()
    return CitizenSessionOut(access_token=session_token, token_type="bearer", expires_in_seconds=1800)


@app.post("/api/v1/citizen-accounts/login", response_model=CitizenSessionOut, tags=["citizen-accounts"])
def citizen_login(payload: CitizenLogin, db: Session = Depends(get_db)):
    if OIDC_REQUIRED:
        raise HTTPException(status_code=410, detail="Local citizen password login is disabled; authenticate with the Pakistan X-Road OIDC provider.")
    account = db.get(CitizenAccount, payload.citizen_id)
    if not account or not verify_password(payload.password, account.password_hash):
        raise HTTPException(status_code=401, detail="Invalid citizen credentials")
    citizen = db.get(Citizen, payload.citizen_id)
    if not citizen or citizen.identity_status != "ACTIVE":
        raise HTTPException(status_code=403, detail="Citizen account is not active")
    from datetime import timedelta
    now = datetime.now(timezone.utc)
    session_token = new_token()
    account.session_token_hash = token_hash(session_token)
    account.session_expires_at = now + timedelta(minutes=30)
    account.last_login_at = now
    db.commit()
    return CitizenSessionOut(access_token=session_token, token_type="bearer", expires_in_seconds=1800)


@app.post("/api/v1/citizen-accounts/logout", tags=["citizen-accounts"])
def citizen_logout(citizen_id: str = Depends(require_citizen), db: Session = Depends(get_db)):
    if OIDC_REQUIRED:
        raise HTTPException(status_code=410, detail="Use the OIDC relying-party logout and refresh-token revocation flow.")
    account = db.get(CitizenAccount, citizen_id)
    if account:
        account.session_token_hash = None
        account.session_expires_at = None
        db.commit()
    return {"status": "logged_out"}


@app.post("/api/v1/citizens/me/profile-change-requests", response_model=ServiceRequestOut, status_code=201, tags=["citizen-services"])
def create_profile_change_request(payload: ProfileChangeCreate, citizen_id: str = Depends(require_citizen), db: Session = Depends(get_db)):
    changes = payload.model_dump(exclude_none=True, exclude={"note"})
    if not changes:
        raise HTTPException(status_code=422, detail="At least one proposed change is required")
    request = CitizenServiceRequest(request_id=str(uuid.uuid4()), citizen_id=citizen_id, request_type="PROFILE_CHANGE", status="PENDING", payload_json=json.dumps(changes), citizen_note=payload.note or "")
    db.add(request)
    db.flush()
    db.add(CitizenServiceAuditEvent(request_id=request.request_id, event_type="SUBMITTED", actor_id=citizen_id, details="Citizen submitted a profile change request"))
    notify(db, citizen_id, "PROFILE_CHANGE_SUBMITTED", request.request_id)
    db.commit()
    db.refresh(request)
    return service_request_out(request)


@app.post("/api/v1/citizens/me/card-requests", response_model=ServiceRequestOut, status_code=201, tags=["citizen-services"])
def create_card_request(payload: CardRequestCreate, citizen_id: str = Depends(require_citizen), db: Session = Depends(get_db)):
    request = CitizenServiceRequest(request_id=str(uuid.uuid4()), citizen_id=citizen_id, request_type="CARD_REQUEST", status="PENDING", payload_json=json.dumps({"card_type": payload.card_type}), citizen_note=payload.note or "")
    db.add(request)
    db.flush()
    db.add(CitizenServiceAuditEvent(request_id=request.request_id, event_type="SUBMITTED", actor_id=citizen_id, details="Citizen submitted a synthetic card request"))
    notify(db, citizen_id, "CARD_REQUEST_SUBMITTED", request.request_id)
    db.commit()
    db.refresh(request)
    return service_request_out(request)


@app.get("/api/v1/citizens/me/service-requests", response_model=list[ServiceRequestOut], tags=["citizen-services"])
def list_my_service_requests(citizen_id: str = Depends(require_citizen), db: Session = Depends(get_db)):
    rows = db.scalars(select(CitizenServiceRequest).where(CitizenServiceRequest.citizen_id == citizen_id).order_by(CitizenServiceRequest.created_at.desc())).all()
    return [service_request_out(row) for row in rows]


@app.get("/api/v1/centres/service-requests", response_model=list[ServiceRequestOut], tags=["citizen-services"])
def list_service_requests(status: str | None = Query(default=None, pattern="^(PENDING|APPROVED|REJECTED|ISSUED)$"), limit: int = Query(default=50, ge=1, le=100), staff: dict = Depends(require_centre_staff), db: Session = Depends(get_db)):
    require_role(staff, "CENTRE_SUPERVISOR", "NADRA_ADMIN")
    stmt = select(CitizenServiceRequest)
    if "NADRA_ADMIN" not in staff["roles"]:
        stmt = stmt.join(Citizen, Citizen.citizen_id == CitizenServiceRequest.citizen_id).join(EnrolmentApplication, EnrolmentApplication.citizen_id == Citizen.citizen_id).where(EnrolmentApplication.centre_id == staff["centre_id"])
    if status:
        stmt = stmt.where(CitizenServiceRequest.status == status)
    rows = db.scalars(stmt.order_by(CitizenServiceRequest.created_at.asc()).limit(limit)).all()
    return [service_request_out(row) for row in rows]


@app.post("/api/v1/centres/service-requests/{request_id}/decision", response_model=ServiceRequestOut, tags=["citizen-services"])
def decide_service_request(request_id: str, payload: ServiceDecision, staff: dict = Depends(require_centre_staff), db: Session = Depends(get_db)):
    require_role(staff, "CENTRE_SUPERVISOR", "NADRA_ADMIN")
    request = db.get(CitizenServiceRequest, request_id)
    if not request:
        raise HTTPException(status_code=404, detail="Service request not found")
    if "NADRA_ADMIN" not in staff["roles"]:
        citizen_application = db.scalar(select(EnrolmentApplication).where(EnrolmentApplication.citizen_id == request.citizen_id, EnrolmentApplication.centre_id == staff["centre_id"]))
        if not citizen_application:
            raise HTTPException(status_code=404, detail="Service request not found")
    if request.status != "PENDING":
        raise HTTPException(status_code=409, detail="Only pending service requests can be decided")
    request.reviewed_by = staff["staff_id"]
    request.decision_reason = payload.reason.strip()
    request.updated_at = datetime.now(timezone.utc)
    if payload.decision == "REJECT":
        request.status = "REJECTED"
        event_type = "REJECTED"
    else:
        request.status = "APPROVED"
        event_type = "APPROVED"
        if request.request_type == "PROFILE_CHANGE":
            changes = json.loads(request.payload_json)
            citizen = db.get(Citizen, request.citizen_id)
            for field, value in changes.items():
                if field in {"full_name", "province", "district", "tehsil", "present_address", "permanent_address"}:
                    setattr(citizen, field, value)
    db.add(CitizenServiceAuditEvent(request_id=request.request_id, event_type=event_type, actor_id=staff["staff_id"], details=payload.reason.strip()))
    notify(db, request.citizen_id, "REQUEST_APPROVED" if event_type == "APPROVED" else "REQUEST_REJECTED", request.request_id)
    db.commit()
    db.refresh(request)
    return service_request_out(request)


@app.post("/api/v1/centres/service-requests/{request_id}/issue-card", response_model=ServiceRequestOut, tags=["citizen-services"])
def issue_synthetic_card(request_id: str, staff: dict = Depends(require_centre_staff), db: Session = Depends(get_db)):
    require_role(staff, "CENTRE_SUPERVISOR", "NADRA_ADMIN")
    request = db.get(CitizenServiceRequest, request_id)
    if not request or request.request_type != "CARD_REQUEST":
        raise HTTPException(status_code=404, detail="Card request not found")
    if request.status != "APPROVED":
        raise HTTPException(status_code=409, detail="Only approved card requests can be issued")
    if "NADRA_ADMIN" not in staff["roles"]:
        citizen_application = db.scalar(select(EnrolmentApplication).where(EnrolmentApplication.citizen_id == request.citizen_id, EnrolmentApplication.centre_id == staff["centre_id"]))
        if not citizen_application:
            raise HTTPException(status_code=404, detail="Card request not found")
    request.status = "ISSUED"
    request.card_reference = "CARD-SYN-" + uuid.uuid4().hex[:12].upper()
    request.updated_at = datetime.now(timezone.utc)
    db.add(CitizenServiceAuditEvent(request_id=request.request_id, event_type="CARD_ISSUED", actor_id=staff["staff_id"], details="Synthetic card reference generated; no physical credential created"))
    notify(db, request.citizen_id, "CARD_ISSUED", request.request_id)
    db.commit()
    db.refresh(request)
    return service_request_out(request)


def service_request_out(request: CitizenServiceRequest) -> ServiceRequestOut:
    return ServiceRequestOut(
        request_id=request.request_id, request_type=request.request_type, status=request.status,
        payload=json.loads(request.payload_json), citizen_note=request.citizen_note,
        decision_reason=request.decision_reason, card_reference=request.card_reference,
        created_at=request.created_at, updated_at=request.updated_at,
    )

@app.get("/api/v1/families/{family_id}", response_model=list[CitizenOut], tags=["families"])
def get_family(family_id: str, staff: dict = Depends(require_centre_staff), db: Session = Depends(get_db)):
    require_role(staff, "NADRA_ADMIN")
    return list(db.scalars(
        select(Citizen).where(Citizen.family_id == family_id).order_by(Citizen.citizen_id)
    ).all())


# Serve the same-origin citizen and centre portal after registering API routes.
app.mount("/portal", StaticFiles(directory="portal"), name="portal")
app.mount("/", StaticFiles(directory="portal", html=True), name="portal-home")
