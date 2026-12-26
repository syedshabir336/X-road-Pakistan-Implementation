from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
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


class CitizenActivation(Base):
    __tablename__ = "citizen_activations"
    activation_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    citizen_id: Mapped[str] = mapped_column(ForeignKey("citizens.citizen_id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    issued_by: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class CitizenAccount(Base):
    __tablename__ = "citizen_accounts"
    citizen_id: Mapped[str] = mapped_column(ForeignKey("citizens.citizen_id"), primary_key=True)
    password_hash: Mapped[str] = mapped_column(String(256))
    session_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True, index=True)
    session_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CitizenServiceRequest(Base):
    __tablename__ = "citizen_service_requests"
    request_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    citizen_id: Mapped[str] = mapped_column(ForeignKey("citizens.citizen_id"), index=True)
    request_type: Mapped[str] = mapped_column(String(30), index=True)
    status: Mapped[str] = mapped_column(String(20), default="PENDING", index=True)
    payload_json: Mapped[str] = mapped_column(Text, default="{}")
    citizen_note: Mapped[str] = mapped_column(String(500), default="")
    decision_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    card_reference: Mapped[str | None] = mapped_column(String(40), nullable=True, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class CitizenServiceAuditEvent(Base):
    __tablename__ = "citizen_service_audit_events"
    event_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    request_id: Mapped[str] = mapped_column(ForeignKey("citizen_service_requests.request_id"), index=True)
    event_type: Mapped[str] = mapped_column(String(40))
    actor_id: Mapped[str] = mapped_column(String(80))
    details: Mapped[str] = mapped_column(Text, default="")
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class CitizenNotification(Base):
    __tablename__ = "citizen_notifications"
    notification_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    citizen_id: Mapped[str] = mapped_column(ForeignKey("citizens.citizen_id"), index=True)
    request_id: Mapped[str | None] = mapped_column(ForeignKey("citizen_service_requests.request_id"), nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(40), index=True)
    message: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class FamilyRelationshipRequest(Base):
    __tablename__ = "family_relationship_requests"
    request_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    requester_citizen_id: Mapped[str] = mapped_column(ForeignKey("citizens.citizen_id"), index=True)
    related_citizen_id: Mapped[str] = mapped_column(ForeignKey("citizens.citizen_id"), index=True)
    relationship_type: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="PENDING", index=True)
    related_party_status: Mapped[str] = mapped_column(String(20), default="PENDING")
    related_party_responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    note: Mapped[str] = mapped_column(String(500), default="")
    decision_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class FamilyRelationship(Base):
    __tablename__ = "family_relationships"
    __table_args__ = (UniqueConstraint("requester_citizen_id", "related_citizen_id", name="uq_family_relationship_pair"),)
    relationship_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    requester_citizen_id: Mapped[str] = mapped_column(ForeignKey("citizens.citizen_id"), index=True)
    related_citizen_id: Mapped[str] = mapped_column(ForeignKey("citizens.citizen_id"), index=True)
    relationship_type: Mapped[str] = mapped_column(String(20))
    approved_request_id: Mapped[str] = mapped_column(ForeignKey("family_relationship_requests.request_id"), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class FamilyRelationshipAuditEvent(Base):
    __tablename__ = "family_relationship_audit_events"
    event_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    request_id: Mapped[str] = mapped_column(ForeignKey("family_relationship_requests.request_id"), index=True)
    event_type: Mapped[str] = mapped_column(String(40))
    actor_id: Mapped[str] = mapped_column(String(80))
    details: Mapped[str] = mapped_column(Text, default="")
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class FamilyRelationshipCorrectionRequest(Base):
    __tablename__ = "family_relationship_correction_requests"
    correction_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    relationship_id: Mapped[str] = mapped_column(ForeignKey("family_relationships.relationship_id"), index=True)
    requester_citizen_id: Mapped[str] = mapped_column(ForeignKey("citizens.citizen_id"), index=True)
    other_citizen_id: Mapped[str] = mapped_column(ForeignKey("citizens.citizen_id"), index=True)
    current_relationship_type: Mapped[str] = mapped_column(String(20))
    proposed_relationship_type: Mapped[str] = mapped_column(String(20))
    requester_reason: Mapped[str] = mapped_column(String(500))
    other_party_status: Mapped[str] = mapped_column(String(20), default="PENDING")
    other_party_reason: Mapped[str] = mapped_column(String(500), default="")
    status: Mapped[str] = mapped_column(String(20), default="PENDING", index=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    decision_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class FamilyRelationshipCorrectionAuditEvent(Base):
    __tablename__ = "family_relationship_correction_audit_events"
    event_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    correction_id: Mapped[str] = mapped_column(ForeignKey("family_relationship_correction_requests.correction_id"), index=True)
    event_type: Mapped[str] = mapped_column(String(40))
    actor_id: Mapped[str] = mapped_column(String(80))
    details: Mapped[str] = mapped_column(Text, default="")
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class FamilyMemberHistoryEvent(Base):
    __tablename__ = "family_member_history_events"
    event_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    citizen_id: Mapped[str] = mapped_column(ForeignKey("citizens.citizen_id"), index=True)
    event_type: Mapped[str] = mapped_column(String(30), index=True)
    effective_date: Mapped[str] = mapped_column(String(10))
    note: Mapped[str] = mapped_column(String(500), default="")
    recorded_by: Mapped[str] = mapped_column(String(80))
    data_classification: Mapped[str] = mapped_column(String(20), default="SYNTHETIC")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class FraudScanRun(Base):
    __tablename__ = "fraud_scan_runs"
    run_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    initiated_by: Mapped[str] = mapped_column(String(80))
    scanned_records: Mapped[int] = mapped_column(Integer, default=0)
    findings_created: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class FraudFinding(Base):
    __tablename__ = "fraud_findings"
    finding_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    citizen_id: Mapped[str] = mapped_column(ForeignKey("citizens.citizen_id"), index=True)
    related_citizen_id: Mapped[str | None] = mapped_column(ForeignKey("citizens.citizen_id"), nullable=True, index=True)
    rule_code: Mapped[str] = mapped_column(String(50), index=True)
    severity: Mapped[str] = mapped_column(String(20), index=True)
    risk_score: Mapped[int] = mapped_column(Integer, default=0)
    summary: Mapped[str] = mapped_column(String(240))
    evidence_json: Mapped[str] = mapped_column(Text, default="{}")
    status: Mapped[str] = mapped_column(String(24), default="OPEN", index=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    reviewed_by: Mapped[str | None] = mapped_column(String(80), nullable=True)
    review_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class FraudFindingAuditEvent(Base):
    __tablename__ = "fraud_finding_audit_events"
    event_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    finding_id: Mapped[str] = mapped_column(ForeignKey("fraud_findings.finding_id"), index=True)
    event_type: Mapped[str] = mapped_column(String(40))
    actor_id: Mapped[str] = mapped_column(String(80))
    details: Mapped[str] = mapped_column(Text, default="")
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class FraudInvestigationCase(Base):
    __tablename__ = "fraud_investigation_cases"
    case_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    title: Mapped[str] = mapped_column(String(160))
    summary: Mapped[str] = mapped_column(String(1000), default="")
    status: Mapped[str] = mapped_column(String(20), default="OPEN", index=True)
    priority: Mapped[str] = mapped_column(String(20), default="MEDIUM", index=True)
    assigned_to: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    created_by: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class FraudCaseFinding(Base):
    __tablename__ = "fraud_case_findings"
    __table_args__ = (UniqueConstraint("case_id", "finding_id", name="uq_fraud_case_finding"),)
    link_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("fraud_investigation_cases.case_id"), index=True)
    finding_id: Mapped[str] = mapped_column(ForeignKey("fraud_findings.finding_id"), index=True)
    added_by: Mapped[str] = mapped_column(String(80))
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class FraudCaseEvidence(Base):
    __tablename__ = "fraud_case_evidence"
    evidence_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("fraud_investigation_cases.case_id"), index=True)
    finding_id: Mapped[str | None] = mapped_column(ForeignKey("fraud_findings.finding_id"), nullable=True, index=True)
    note: Mapped[str] = mapped_column(String(2000))
    source_reference: Mapped[str | None] = mapped_column(String(240), nullable=True)
    recorded_by: Mapped[str] = mapped_column(String(80))
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class FraudCaseAuditEvent(Base):
    __tablename__ = "fraud_case_audit_events"
    event_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("fraud_investigation_cases.case_id"), index=True)
    event_type: Mapped[str] = mapped_column(String(40))
    actor_id: Mapped[str] = mapped_column(String(80))
    details: Mapped[str] = mapped_column(Text, default="")
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
