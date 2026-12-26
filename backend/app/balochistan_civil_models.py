from datetime import date, datetime, timezone

from sqlalchemy import Date, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class BalochistanCivilBase(DeclarativeBase):
    pass


class CivilRegistration(BalochistanCivilBase):
    __tablename__ = "balochistan_civil_registrations"

    registration_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    registration_number: Mapped[str] = mapped_column(String(48), unique=True, index=True)
    event_type: Mapped[str] = mapped_column(String(16), index=True)
    local_government_code: Mapped[str] = mapped_column(String(40), ForeignKey("balochistan_local_government_offices.office_code"), index=True)
    local_government_name: Mapped[str] = mapped_column(String(160))
    district_code: Mapped[str] = mapped_column(String(24), index=True)
    district_name: Mapped[str] = mapped_column(String(100))
    tehsil_or_town: Mapped[str] = mapped_column(String(100))
    event_date: Mapped[date] = mapped_column(Date)
    event_place: Mapped[str] = mapped_column(String(200))
    subject_name: Mapped[str] = mapped_column(String(160))
    father_or_groom_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    mother_or_bride_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    other_party_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    applicant_name: Mapped[str] = mapped_column(String(160))
    applicant_relationship: Mapped[str] = mapped_column(String(80))
    supporting_reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="SUBMITTED", index=True)
    certificate_number: Mapped[str | None] = mapped_column(String(48), nullable=True, unique=True)
    data_classification: Mapped[str] = mapped_column(String(20), default="SYNTHETIC")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class CivilRegistrationAudit(BalochistanCivilBase):
    __tablename__ = "balochistan_civil_registration_audit"

    audit_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    registration_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("balochistan_civil_registrations.registration_id"), index=True
    )
    previous_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    new_status: Mapped[str] = mapped_column(String(24))
    actor: Mapped[str] = mapped_column(String(120))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class LocalGovernmentOffice(BalochistanCivilBase):
    __tablename__ = "balochistan_local_government_offices"

    office_code: Mapped[str] = mapped_column(String(40), primary_key=True)
    office_name: Mapped[str] = mapped_column(String(160), index=True)
    office_type: Mapped[str] = mapped_column(String(32), index=True)
    district_code: Mapped[str] = mapped_column(String(24), index=True)
    district_name: Mapped[str] = mapped_column(String(100))
    tehsil_or_town: Mapped[str] = mapped_column(String(100))
    parent_office_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    is_demo: Mapped[bool] = mapped_column(default=True)
    data_classification: Mapped[str] = mapped_column(String(20), default="SYNTHETIC")
