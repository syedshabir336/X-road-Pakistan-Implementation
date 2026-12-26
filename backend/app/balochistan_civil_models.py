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


class CivilUser(BalochistanCivilBase):
    __tablename__ = "balochistan_civil_users"

    user_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    username: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    subject: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    password_salt: Mapped[str] = mapped_column(String(64))
    password_hash: Mapped[str] = mapped_column(String(64))
    is_active: Mapped[bool] = mapped_column(default=True, index=True)
    district_code: Mapped[str | None] = mapped_column(String(24), nullable=True, index=True)
    office_code: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class CivilLoginThrottle(BalochistanCivilBase):
    __tablename__ = "balochistan_civil_login_throttles"

    username_key: Mapped[str] = mapped_column(String(120), primary_key=True)
    failure_count: Mapped[int] = mapped_column(default=0)
    window_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class CivilUserRole(BalochistanCivilBase):
    __tablename__ = "balochistan_civil_user_roles"

    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("balochistan_civil_users.user_id", ondelete="CASCADE"), primary_key=True)
    role: Mapped[str] = mapped_column(String(48), primary_key=True)


class CivilApiKey(BalochistanCivilBase):
    __tablename__ = "balochistan_civil_api_keys"

    api_key_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    key_prefix: Mapped[str] = mapped_column(String(16), index=True)
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_by_user_id: Mapped[str] = mapped_column(String(36), ForeignKey("balochistan_civil_users.user_id"))
    is_active: Mapped[bool] = mapped_column(default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CivilApiKeyRole(BalochistanCivilBase):
    __tablename__ = "balochistan_civil_api_key_roles"

    api_key_id: Mapped[str] = mapped_column(String(36), ForeignKey("balochistan_civil_api_keys.api_key_id", ondelete="CASCADE"), primary_key=True)
    role: Mapped[str] = mapped_column(String(48), primary_key=True)


class CivilSecurityAudit(BalochistanCivilBase):
    __tablename__ = "balochistan_civil_security_audit"

    event_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    actor: Mapped[str] = mapped_column(String(160), index=True)
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    target: Mapped[str] = mapped_column(String(160))
    details: Mapped[str | None] = mapped_column(Text, nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)
