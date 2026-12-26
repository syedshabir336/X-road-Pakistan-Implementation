from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


class Citizen(Base):
    __tablename__ = "citizens"
    citizen_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    cnic: Mapped[str] = mapped_column(String(15), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(160), index=True)
    date_of_birth: Mapped[str] = mapped_column(String(10))
    gender: Mapped[str] = mapped_column(String(20))
    province: Mapped[str] = mapped_column(String(40), index=True)
    district: Mapped[str] = mapped_column(String(80), index=True)
    tehsil: Mapped[str] = mapped_column(String(80))
    present_address: Mapped[str] = mapped_column(String(240))
    permanent_address: Mapped[str] = mapped_column(String(240))
    identity_status: Mapped[str] = mapped_column(String(20), default="ACTIVE")
    family_id: Mapped[str] = mapped_column(String(32), index=True)
    data_classification: Mapped[str] = mapped_column(String(20), default="SYNTHETIC")
    is_seeded: Mapped[bool] = mapped_column(Boolean, default=True)


class EnrolmentApplication(Base):
    __tablename__ = "enrolment_applications"
    application_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    centre_id: Mapped[str] = mapped_column(String(64), index=True)
    cnic: Mapped[str] = mapped_column(String(15), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(160))
    date_of_birth: Mapped[str] = mapped_column(String(10))
    gender: Mapped[str] = mapped_column(String(20))
    province: Mapped[str] = mapped_column(String(40))
    district: Mapped[str] = mapped_column(String(80))
    tehsil: Mapped[str] = mapped_column(String(80))
    present_address: Mapped[str] = mapped_column(String(240))
    permanent_address: Mapped[str] = mapped_column(String(240))
    family_id: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(20), default="PENDING", index=True)
    submitted_by: Mapped[str] = mapped_column(String(80))
    reviewed_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    decision_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    citizen_id: Mapped[str | None] = mapped_column(String(32), nullable=True, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class EnrolmentAuditEvent(Base):
    __tablename__ = "enrolment_audit_events"
    event_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    application_id: Mapped[str] = mapped_column(ForeignKey("enrolment_applications.application_id"), index=True)
    event_type: Mapped[str] = mapped_column(String(40))
    actor_id: Mapped[str] = mapped_column(String(80))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    details: Mapped[str] = mapped_column(Text, default="")
