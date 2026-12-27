from datetime import datetime, timezone
from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from .balochistan_civil_models import BalochistanCivilBase

class DomicileApplication(BalochistanCivilBase):
    __tablename__ = "balochistan_domicile_applications"
    application_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    application_number: Mapped[str] = mapped_column(String(48), unique=True, index=True)
    certificate_type: Mapped[str] = mapped_column(String(16), index=True)
    applicant_subject: Mapped[str] = mapped_column(String(160), index=True)
    applicant_name: Mapped[str] = mapped_column(String(160))
    cnic_last4: Mapped[str] = mapped_column(String(4))
    identity_verification_ref: Mapped[str] = mapped_column(String(160))
    district_code: Mapped[str] = mapped_column(String(24), index=True)
    tehsil_or_town: Mapped[str] = mapped_column(String(100))
    permanent_address: Mapped[str] = mapped_column(Text)
    current_address: Mapped[str] = mapped_column(Text)
    document_references: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(32), default="SUBMITTED", index=True)
    policy_version: Mapped[str] = mapped_column(String(40))
    verification_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_by: Mapped[str | None] = mapped_column(String(160), nullable=True)
    approved_by: Mapped[str | None] = mapped_column(String(160), nullable=True)
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    certificate_number: Mapped[str | None] = mapped_column(String(48), nullable=True, unique=True)
    verification_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

class DomicileApplicationAudit(BalochistanCivilBase):
    __tablename__ = "balochistan_domicile_application_audit"
    audit_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    application_id: Mapped[str] = mapped_column(String(36), ForeignKey("balochistan_domicile_applications.application_id"), index=True)
    previous_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    new_status: Mapped[str] = mapped_column(String(32))
    actor: Mapped[str] = mapped_column(String(160))
    action: Mapped[str] = mapped_column(String(40))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
