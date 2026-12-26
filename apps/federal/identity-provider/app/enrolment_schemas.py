from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class EnrolmentCreate(BaseModel):
    cnic: str = Field(pattern=r"^00000-\d{7}-\d$")
    full_name: str = Field(min_length=2, max_length=160)
    date_of_birth: date
    gender: Literal["FEMALE", "MALE", "OTHER"]
    province: str = Field(min_length=2, max_length=40)
    district: str = Field(min_length=2, max_length=80)
    tehsil: str = Field(min_length=2, max_length=80)
    present_address: str = Field(min_length=5, max_length=240)
    permanent_address: str = Field(min_length=5, max_length=240)
    family_id: str | None = Field(default=None, max_length=32)

    @field_validator("full_name", "province", "district", "tehsil", "present_address", "permanent_address")
    @classmethod
    def trim_text(cls, value: str) -> str:
        return value.strip()


class EnrolmentDecision(BaseModel):
    decision: Literal["APPROVE", "REJECT"]
    reason: str = Field(min_length=3, max_length=500)


class EnrolmentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    application_id: str
    centre_id: str
    status: str
    submitted_by: str
    reviewed_by: str | None
    decision_reason: str | None
    citizen_id: str | None
    created_at: datetime
    updated_at: datetime


class EnrolmentAuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    event_id: int
    application_id: str
    event_type: str
    actor_id: str
    occurred_at: datetime
    details: str
