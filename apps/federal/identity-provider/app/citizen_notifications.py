from datetime import datetime, timezone
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import DateTime, ForeignKey, String, Text, select
from .citizen_security import require_citizen
from .database import get_db
from sqlalchemy.orm import Mapped, Session, mapped_column

from .models import CitizenNotification

router = APIRouter(tags=["citizen-notifications"])


_MESSAGES = {
    "PROFILE_CHANGE_SUBMITTED": "Your profile change request was received.",
    "CARD_REQUEST_SUBMITTED": "Your synthetic card request was received.",
    "REQUEST_APPROVED": "Your service request was approved.",
    "REQUEST_REJECTED": "Your service request was not approved.",
    "CARD_ISSUED": "Your synthetic card reference was issued.",
    "CARD_PRODUCTION_STARTED": "Production of your synthetic card has started.",
    "CARD_PRODUCED": "Your synthetic card has been marked as produced.",
    "CARD_DISPATCHED": "Your synthetic card has been marked as dispatched.",
    "CARD_DELIVERED": "Your synthetic card has been marked as delivered.",
    "FAMILY_RELATIONSHIP_SUBMITTED": "Your family relationship request was received for review.",
    "FAMILY_RELATIONSHIP_CONSENT_REQUIRED": "A synthetic family relationship request needs your response.",
    "FAMILY_RELATIONSHIP_CONSENT_RECEIVED": "The other citizen accepted your synthetic family relationship request; it is awaiting staff review.",
    "FAMILY_RELATIONSHIP_APPROVED": "Your family relationship request was approved.",
    "FAMILY_RELATIONSHIP_REJECTED": "Your family relationship request was not approved.",
}


def notify(db: Session, citizen_id: str, event_type: str, request_id: str | None = None) -> None:
    """Queue a privacy-minimal in-app notice; never include identity/profile values."""
    message = _MESSAGES.get(event_type)
    if not message:
        raise ValueError("Unsupported citizen notification event")
    db.add(CitizenNotification(
        notification_id=str(uuid.uuid4()),
        citizen_id=citizen_id,
        request_id=request_id,
        event_type=event_type,
        message=message,
    ))


@router.get("/api/v1/citizens/me/notifications")
def list_notifications(
    unread_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=100),
    citizen_id: str = Depends(require_citizen),
    db: Session = Depends(get_db),
):
    stmt = select(CitizenNotification).where(CitizenNotification.citizen_id == citizen_id)
    if unread_only:
        stmt = stmt.where(CitizenNotification.read_at.is_(None))
    rows = db.scalars(stmt.order_by(CitizenNotification.created_at.desc()).limit(limit)).all()
    return [{
        "notification_id": row.notification_id,
        "request_id": row.request_id,
        "event_type": row.event_type,
        "message": row.message,
        "created_at": row.created_at,
        "read_at": row.read_at,
    } for row in rows]


@router.post("/api/v1/citizens/me/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: str,
    citizen_id: str = Depends(require_citizen),
    db: Session = Depends(get_db),
):
    row = db.scalar(select(CitizenNotification).where(
        CitizenNotification.notification_id == notification_id,
        CitizenNotification.citizen_id == citizen_id,
    ))
    if not row:
        raise HTTPException(404, "Notification not found")
    if row.read_at is None:
        row.read_at = datetime.now(timezone.utc)
        db.commit()
    return {"notification_id": row.notification_id, "read": True}


@router.post("/api/v1/citizens/me/notifications/read-all")
def mark_all_notifications_read(
    citizen_id: str = Depends(require_citizen),
    db: Session = Depends(get_db),
):
    rows = db.scalars(select(CitizenNotification).where(
        CitizenNotification.citizen_id == citizen_id,
        CitizenNotification.read_at.is_(None),
    )).all()
    now = datetime.now(timezone.utc)
    for row in rows:
        row.read_at = now
    db.commit()
    return {"marked_read": len(rows)}
