from datetime import datetime, timezone
import uuid

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, Session, mapped_column

from .models import CitizenNotification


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
