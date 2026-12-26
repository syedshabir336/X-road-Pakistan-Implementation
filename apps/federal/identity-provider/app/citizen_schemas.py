from pydantic import BaseModel, ConfigDict, Field

class ActivationCodeOut(BaseModel):
    citizen_id: str
    activation_code: str
    expires_in_seconds: int

class CitizenActivate(BaseModel):
    citizen_id: str = Field(min_length=8, max_length=32)
    activation_code: str = Field(min_length=32, max_length=128)
    password: str = Field(min_length=12, max_length=128)

class CitizenLogin(BaseModel):
    citizen_id: str = Field(min_length=8, max_length=32)
    password: str = Field(min_length=12, max_length=128)

class CitizenSessionOut(BaseModel):
    access_token: str
    token_type: str
    expires_in_seconds: int

class CitizenSelfOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    citizen_id: str
    full_name: str
    date_of_birth: str
    gender: str
    province: str
    district: str
    tehsil: str
    present_address: str
    permanent_address: str
    identity_status: str
    family_id: str
    data_classification: str


from datetime import datetime
from typing import Any, Literal

class ProfileChangeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    province: str | None = Field(default=None, min_length=2, max_length=40)
    district: str | None = Field(default=None, min_length=2, max_length=80)
    tehsil: str | None = Field(default=None, min_length=2, max_length=80)
    present_address: str | None = Field(default=None, min_length=3, max_length=240)
    permanent_address: str | None = Field(default=None, min_length=3, max_length=240)
    note: str | None = Field(default=None, max_length=500)

class CardRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    card_type: Literal["NEW", "REPLACEMENT", "RENEWAL"]
    note: str | None = Field(default=None, max_length=500)

class ServiceDecision(BaseModel):
    decision: Literal["APPROVE", "REJECT"]
    reason: str = Field(min_length=3, max_length=500)

class ServiceRequestOut(BaseModel):
    request_id: str
    request_type: str
    status: str
    payload: dict[str, Any]
    citizen_note: str
    decision_reason: str | None
    card_reference: str | None
    created_at: datetime
    updated_at: datetime
