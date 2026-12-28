from datetime import datetime, timezone
from sqlalchemy import DateTime, String, Text, Index, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

class Base(DeclarativeBase):
    pass

class Complaint(Base):
    __tablename__ = "ip_complaints"
    complaint_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    reference: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    citizen_subject: Mapped[str] = mapped_column(String(200), index=True)
    category: Mapped[str] = mapped_column(String(48), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    area_label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="RECEIVED", nullable=False, index=True)
    assigned_unit: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)

Index("ix_ip_complaints_subject_created", Complaint.citizen_subject, Complaint.created_at)

class ComplaintEvent(Base):
    __tablename__ = "ip_complaint_events"
    event_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    complaint_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    actor_subject: Mapped[str] = mapped_column(String(200), nullable=False)
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    to_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)


class ComplaintIdempotency(Base):
    __tablename__ = "ip_complaint_idempotency"
    __table_args__ = (UniqueConstraint("citizen_subject", "key_hash", name="uq_ip_idempotency_subject_key"),)
    idempotency_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    citizen_subject: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    key_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    complaint_id: Mapped[str] = mapped_column(String(36), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
