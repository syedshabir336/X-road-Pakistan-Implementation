import base64
import hashlib
import hmac
import json
import os
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import ForeignKey, String, DateTime, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from .centre_security import require_centre_staff, require_role
from .citizen_security import require_citizen
from .database import Base, get_db
from .models import CitizenServiceRequest, CitizenServiceAuditEvent, EnrolmentApplication\nfrom .citizen_notifications import notify

router = APIRouter(tags=["synthetic-card-production"])


class CardProduction(Base):
    __tablename__ = "synthetic_card_production"
    request_id: Mapped[str] = mapped_column(ForeignKey("citizen_service_requests.request_id"), primary_key=True)
    status: Mapped[str] = mapped_column(String(24), default="IN_PRODUCTION", index=True)
    tracking_reference: Mapped[str | None] = mapped_column(String(40), nullable=True, unique=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    produced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


def _secret():
    key = os.getenv("SYNTHETIC_CARD_QR_SECRET", "")
    if len(key.encode()) < 32:
        raise HTTPException(503, "Synthetic QR signing is not configured")
    return key.encode()


def _qr(request_id, card_reference):
    payload = json.dumps({"v": 1, "synthetic": True, "request_id": request_id,
                          "card_reference": card_reference}, separators=(",", ":"), sort_keys=True).encode()
    body = base64.urlsafe_b64encode(payload).rstrip(b"=")
    sig = hmac.new(_secret(), body, hashlib.sha256).digest()
    return body.decode() + "." + base64.urlsafe_b64encode(sig).rstrip(b"=").decode()


def _decode(token):
    try:
        body_text, sig_text = token.split(".", 1)
        body = body_text.encode("ascii")
        sig = base64.urlsafe_b64decode(sig_text + "=" * (-len(sig_text) % 4))
        if not hmac.compare_digest(sig, hmac.new(_secret(), body, hashlib.sha256).digest()):
            raise ValueError()
        data = json.loads(base64.urlsafe_b64decode(body_text + "=" * (-len(body_text) % 4)))
        if set(data) != {"v", "synthetic", "request_id", "card_reference"} or data["v"] != 1 or data["synthetic"] is not True:
            raise ValueError()
        return data
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(400, "Invalid synthetic QR credential") from exc


def _request(request_id, staff, db):
    require_role(staff, "CENTRE_SUPERVISOR", "NADRA_ADMIN")
    req = db.get(CitizenServiceRequest, request_id)
    if not req or req.request_type != "CARD_REQUEST":
        raise HTTPException(404, "Card request not found")
    if "NADRA_ADMIN" not in staff["roles"]:
        app = db.scalar(select(EnrolmentApplication).where(
            EnrolmentApplication.citizen_id == req.citizen_id,
            EnrolmentApplication.centre_id == staff["centre_id"]))
        if not app:
            raise HTTPException(404, "Card request not found")
    if req.status != "ISSUED" or not req.card_reference:
        raise HTTPException(409, "Card request must be approved and issued first")
    return req


def _audit(db, request_id, actor, event, details):
    db.add(CitizenServiceAuditEvent(request_id=request_id, actor_id=actor, event_type=event, details=details))


def _out(record, req, qr=False):
    result = {"request_id": record.request_id, "card_reference": req.card_reference,
              "status": record.status, "tracking_reference": record.tracking_reference,
              "started_at": record.started_at, "produced_at": record.produced_at,
              "dispatched_at": record.dispatched_at, "delivered_at": record.delivered_at,
              "data_classification": "SYNTHETIC"}
    if qr and record.produced_at:
        result["qr_token"] = _qr(record.request_id, req.card_reference)
    return result


@router.post("/api/v1/centres/card-production/{request_id}/start")
def start(request_id: str, staff: dict = Depends(require_centre_staff), db: Session = Depends(get_db)):
    req = _request(request_id, staff, db)
    if db.get(CardProduction, request_id):
        raise HTTPException(409, "Production already started")
    rec = CardProduction(request_id=request_id, status="IN_PRODUCTION")
    db.add(rec)
    _audit(db, request_id, staff["staff_id"], "PRODUCTION_STARTED", "Synthetic production started")\n    notify(db, req.citizen_id, "CARD_PRODUCTION_STARTED", request_id)
    db.commit()
    db.refresh(rec)
    return _out(rec, req)


@router.post("/api/v1/centres/card-production/{request_id}/complete")
def complete(request_id: str, staff: dict = Depends(require_centre_staff), db: Session = Depends(get_db)):
    req = _request(request_id, staff, db)
    rec = db.get(CardProduction, request_id)
    if not rec or rec.status != "IN_PRODUCTION":
        raise HTTPException(409, "Card must be in production before completion")
    _secret()
    rec.status, rec.produced_at = "PRODUCED", datetime.now(timezone.utc)
    _audit(db, request_id, staff["staff_id"], "CARD_PRODUCED", "Synthetic card produced; no physical credential created")\n    notify(db, req.citizen_id, "CARD_PRODUCED", request_id)
    db.commit()
    db.refresh(rec)
    return _out(rec, req, True)


@router.post("/api/v1/centres/card-production/{request_id}/dispatch")
def dispatch(request_id: str, staff: dict = Depends(require_centre_staff), db: Session = Depends(get_db)):
    req = _request(request_id, staff, db)
    rec = db.get(CardProduction, request_id)
    if not rec or rec.status != "PRODUCED":
        raise HTTPException(409, "Only produced cards can be dispatched")
    rec.status, rec.dispatched_at = "DISPATCHED", datetime.now(timezone.utc)
    rec.tracking_reference = "SHIP-SYN-" + uuid.uuid4().hex[:12].upper()
    _audit(db, request_id, staff["staff_id"], "CARD_DISPATCHED", "Synthetic dispatch recorded; no carrier contacted")\n    notify(db, req.citizen_id, "CARD_DISPATCHED", request_id)
    db.commit()
    db.refresh(rec)
    return _out(rec, req)


@router.post("/api/v1/centres/card-production/{request_id}/deliver")
def deliver(request_id: str, staff: dict = Depends(require_centre_staff), db: Session = Depends(get_db)):
    req = _request(request_id, staff, db)
    rec = db.get(CardProduction, request_id)
    if not rec or rec.status != "DISPATCHED":
        raise HTTPException(409, "Only dispatched cards can be delivered")
    rec.status, rec.delivered_at = "DELIVERED", datetime.now(timezone.utc)
    _audit(db, request_id, staff["staff_id"], "CARD_DELIVERED", "Synthetic delivery recorded; no physical delivery occurred")\n    notify(db, req.citizen_id, "CARD_DELIVERED", request_id)
    db.commit()
    db.refresh(rec)
    return _out(rec, req)


@router.get("/api/v1/citizens/me/cards")
def my_cards(citizen_id: str = Depends(require_citizen), db: Session = Depends(get_db)):
    requests = db.scalars(select(CitizenServiceRequest).where(
        CitizenServiceRequest.citizen_id == citizen_id,
        CitizenServiceRequest.request_type == "CARD_REQUEST",
        CitizenServiceRequest.status == "ISSUED").order_by(CitizenServiceRequest.created_at.desc())).all()
    return [_out(rec, req, True) for req in requests
            if (rec := db.get(CardProduction, req.request_id)) is not None]


@router.get("/api/v1/cards/verify")
def verify(token: str = Query(min_length=20, max_length=2048), db: Session = Depends(get_db)):
    data = _decode(token)
    req = db.get(CitizenServiceRequest, data["request_id"])
    rec = db.get(CardProduction, data["request_id"])
    valid = bool(req and rec and req.request_type == "CARD_REQUEST"
                 and req.card_reference == data["card_reference"]
                 and rec.status in {"PRODUCED", "DISPATCHED", "DELIVERED"})
    return {"valid": valid, "synthetic": True, "data_classification": "SYNTHETIC",
            "card_reference": data["card_reference"] if valid else None,
            "production_status": rec.status if valid else None,
            "message": "Local synthetic demo credential only; not a government identity document." if valid
                       else "Synthetic card reference is not active"}
