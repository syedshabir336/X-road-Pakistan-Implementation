from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

RELATIONSHIP_TYPES = {"PARENT", "CHILD", "SPOUSE", "SIBLING", "GUARDIAN", "DEPENDENT", "OTHER"}

class FamilyRelationshipCreate(BaseModel):
    related_citizen_id: str = Field(min_length=8, max_length=32)
    relationship_type: str = Field(pattern="^(PARENT|CHILD|SPOUSE|SIBLING|GUARDIAN|DEPENDENT|OTHER)$")
    note: str = Field(default="", max_length=500)

class FamilyRelationshipDecision(BaseModel):
    decision: str = Field(pattern="^(APPROVE|REJECT)$")
    reason: str = Field(min_length=3, max_length=500)

class FamilyRelationshipRequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    request_id: str
    requester_citizen_id: str
    related_citizen_id: str
    relationship_type: str
    status: str
    related_party_status: str
    note: str
    decision_reason: str | None
    created_at: datetime
    updated_at: datetime


class FamilyRelationshipConsent(BaseModel):
    decision: str = Field(pattern="^(ACCEPT|DECLINE)$")
    reason: str = Field(default="", max_length=500)


class FamilyRelationshipCorrectionCreate(BaseModel):
    proposed_relationship_type: str = Field(pattern="^(PARENT|CHILD|SPOUSE|SIBLING|GUARDIAN|DEPENDENT|OTHER)$")
    reason: str = Field(min_length=10, max_length=500)


class FamilyRelationshipCorrectionConsent(BaseModel):
    decision: str = Field(pattern="^(ACCEPT|DECLINE)$")
    reason: str = Field(default="", max_length=500)


class FamilyRelationshipCorrectionDecision(BaseModel):
    decision: str = Field(pattern="^(APPROVE|REJECT)$")
    reason: str = Field(min_length=3, max_length=500)


class FamilyMemberHistoryCreate(BaseModel):
    event_type: str = Field(pattern="^(DECEASED_RECORDED|HISTORICAL_NOTE|STATUS_CLARIFICATION)$")
    effective_date: str = Field(pattern="^\\d{4}-\\d{2}-\\d{2}$")
    note: str = Field(min_length=3, max_length=500)

    @field_validator("effective_date")
    @classmethod
    def validate_effective_date(cls, value: str) -> str:
        try:
            date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError("effective_date must be a real calendar date in YYYY-MM-DD format") from exc
        return value
