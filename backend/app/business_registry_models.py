"""Independent business registry persistence models."""
from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

def utcnow(): return datetime.now(timezone.utc)
class BusinessRegistryBase(DeclarativeBase): pass
class Business(BusinessRegistryBase):
    __tablename__="business_registry_businesses"
    __table_args__=(Index("ix_business_registry_name_normalized","name_normalized"),Index("ix_business_registry_status_authority","status","registering_authority"))
    business_id:Mapped[str]=mapped_column(String(36),primary_key=True)
    registration_number:Mapped[str|None]=mapped_column(String(48),unique=True,nullable=True,index=True)
    name:Mapped[str]=mapped_column(String(200)); name_normalized:Mapped[str]=mapped_column(String(200),unique=True)
    entity_type:Mapped[str]=mapped_column(String(40),index=True); registering_authority:Mapped[str]=mapped_column(String(32),index=True)
    jurisdiction_province:Mapped[str|None]=mapped_column(String(32),nullable=True,index=True)
    registered_address:Mapped[str]=mapped_column(String(500)); district:Mapped[str|None]=mapped_column(String(100),nullable=True)
    business_activity:Mapped[str]=mapped_column(String(500)); email:Mapped[str]=mapped_column(String(254))
    phone:Mapped[str|None]=mapped_column(String(32),nullable=True); authorized_share_capital:Mapped[int|None]=mapped_column(Integer,nullable=True); paid_up_share_capital:Mapped[int|None]=mapped_column(Integer,nullable=True); currency:Mapped[str]=mapped_column(String(3),default="PKR"); status:Mapped[str]=mapped_column(String(24),default="NAME_RESERVED",index=True)
    applicant_reference:Mapped[str]=mapped_column(String(120)); data_classification:Mapped[str]=mapped_column(String(20),default="SYNTHETIC")
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow); updated_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow,onupdate=utcnow)
    owners:Mapped[list["BusinessOwner"]]=relationship(back_populates="business",cascade="all, delete-orphan")
    events:Mapped[list["BusinessRegistryEvent"]]=relationship(back_populates="business")
class BusinessOwner(BusinessRegistryBase):
    __tablename__="business_registry_owners"
    owner_id:Mapped[str]=mapped_column(String(36),primary_key=True)
    business_id:Mapped[str]=mapped_column(ForeignKey("business_registry_businesses.business_id",ondelete="CASCADE"),index=True)
    full_name:Mapped[str]=mapped_column(String(160)); identity_reference:Mapped[str]=mapped_column(String(80))
    role:Mapped[str]=mapped_column(String(32)); ownership_percent:Mapped[int]=mapped_column(Integer,default=0)
    is_beneficial_owner:Mapped[bool]=mapped_column(Boolean,default=False)
    business:Mapped[Business]=relationship(back_populates="owners")
class BusinessRegistryEvent(BusinessRegistryBase):
    __tablename__="business_registry_events"
    event_id:Mapped[str]=mapped_column(String(36),primary_key=True)
    business_id:Mapped[str]=mapped_column(ForeignKey("business_registry_businesses.business_id"),index=True)
    event_type:Mapped[str]=mapped_column(String(48)); previous_status:Mapped[str|None]=mapped_column(String(24),nullable=True)
    new_status:Mapped[str]=mapped_column(String(24)); actor:Mapped[str]=mapped_column(String(120))
    note:Mapped[str|None]=mapped_column(Text,nullable=True); occurred_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow)
    business:Mapped[Business]=relationship(back_populates="events")

class BusinessStatutoryFiling(BusinessRegistryBase):
    __tablename__="business_registry_filings"
    __table_args__=(Index("ix_business_registry_filings_business_status","business_id","status"),)
    filing_id:Mapped[str]=mapped_column(String(36),primary_key=True)
    business_id:Mapped[str]=mapped_column(ForeignKey("business_registry_businesses.business_id"),index=True)
    filing_type:Mapped[str]=mapped_column(String(48),index=True)
    reporting_period:Mapped[str|None]=mapped_column(String(20),nullable=True)
    details:Mapped[dict]=mapped_column(JSON,nullable=False)
    status:Mapped[str]=mapped_column(String(20),default="SUBMITTED",index=True)
    submitted_by:Mapped[str]=mapped_column(String(120))
    registrar_note:Mapped[str|None]=mapped_column(Text,nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow)
    decided_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    business:Mapped[Business]=relationship()

class BusinessOwnershipChange(BusinessRegistryBase):
    __tablename__="business_registry_ownership_changes"
    __table_args__=(Index("ix_business_registry_ownership_changes_business_status","business_id","status"),)
    change_id:Mapped[str]=mapped_column(String(36),primary_key=True)
    business_id:Mapped[str]=mapped_column(ForeignKey("business_registry_businesses.business_id"),index=True)
    previous_owners:Mapped[list]=mapped_column(JSON,nullable=False)
    proposed_owners:Mapped[list]=mapped_column(JSON,nullable=False)
    authorized_share_capital:Mapped[int|None]=mapped_column(Integer,nullable=True)
    paid_up_share_capital:Mapped[int|None]=mapped_column(Integer,nullable=True)
    currency:Mapped[str]=mapped_column(String(3),default="PKR")
    reason:Mapped[str]=mapped_column(String(1000))
    status:Mapped[str]=mapped_column(String(20),default="SUBMITTED",index=True)
    submitted_by:Mapped[str]=mapped_column(String(120))
    registrar_note:Mapped[str|None]=mapped_column(Text,nullable=True)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow)
    decided_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    business:Mapped[Business]=relationship()


class BusinessRegistryRegistrarCredential(BusinessRegistryBase):
    __tablename__="business_registry_registrar_credentials"
    __table_args__=(Index("ix_business_registry_registrar_credentials_registrar_id","registrar_id"),)
    credential_id:Mapped[str]=mapped_column(String(36),primary_key=True)
    registrar_id:Mapped[str]=mapped_column(String(120),nullable=False)
    authority:Mapped[str]=mapped_column(String(32),nullable=False)
    province:Mapped[str|None]=mapped_column(String(32),nullable=True)
    roles:Mapped[list]=mapped_column(JSON,nullable=False)
    key_hash:Mapped[str]=mapped_column(String(64),unique=True,nullable=False)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow)
    expires_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    revoked_at:Mapped[datetime|None]=mapped_column(DateTime(timezone=True),nullable=True)
    revoked_by:Mapped[str|None]=mapped_column(String(120),nullable=True)
    created_by:Mapped[str]=mapped_column(String(120),nullable=False)


class BusinessRegistryCredentialAuditEvent(BusinessRegistryBase):
    """Append-only audit event for registrar credential administration."""
    __tablename__="business_registry_credential_audit_events"
    __table_args__=(Index("ix_business_registry_credential_audit_credential_time","credential_id","occurred_at"),)
    event_id:Mapped[str]=mapped_column(String(36),primary_key=True)
    credential_id:Mapped[str]=mapped_column(String(36),nullable=False,index=True)
    action:Mapped[str]=mapped_column(String(24),nullable=False)
    operator_id:Mapped[str]=mapped_column(String(120),nullable=False)
    occurred_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),default=utcnow,nullable=False)
    outcome:Mapped[str]=mapped_column(String(24),nullable=False)
    related_credential_id:Mapped[str|None]=mapped_column(String(36),nullable=True)
