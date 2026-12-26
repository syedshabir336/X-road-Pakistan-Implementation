from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


EventType = Literal["BIRTH", "DEATH", "MARRIAGE"]


class CivilAuthLogin(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=256)


class CivilAuthTokenOut(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class CivilRegistrationCreate(BaseModel):
    event_type: EventType
    local_government_code: str = Field(min_length=2, max_length=40)
    event_date: date
    event_place: str = Field(min_length=2, max_length=200)
    subject_name: str = Field(min_length=2, max_length=160)
    father_or_groom_name: str | None = Field(default=None, max_length=160)
    mother_or_bride_name: str | None = Field(default=None, max_length=160)
    other_party_name: str | None = Field(default=None, max_length=160)
    applicant_name: str = Field(min_length=2, max_length=160)
    applicant_relationship: str = Field(min_length=2, max_length=80)
    supporting_reference: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def validate_event_parties(self):
        if self.event_type == "BIRTH" and not (self.father_or_groom_name or self.mother_or_bride_name):
            raise ValueError("A birth registration requires at least one parent name.")
        if self.event_type == "MARRIAGE" and not (self.father_or_groom_name and self.mother_or_bride_name):
            raise ValueError("A marriage registration requires both party names in the groom and bride fields.")
        return self


class CivilRegistrationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    registration_id: str
    registration_number: str
    event_type: EventType
    local_government_code: str
    local_government_name: str
    district_code: str
    district_name: str
    tehsil_or_town: str
    event_date: date
    event_place: str
    subject_name: str
    father_or_groom_name: str | None
    mother_or_bride_name: str | None
    other_party_name: str | None
    applicant_name: str
    applicant_relationship: str
    supporting_reference: str | None
    status: str
    certificate_number: str | None
    data_classification: str
    created_at: datetime
    updated_at: datetime


class CivilWorkflowAction(BaseModel):
    action: Literal["START_REVIEW", "APPROVE", "REJECT", "ISSUE_CERTIFICATE"]
    actor: str | None = Field(default=None, max_length=120)
    note: str | None = Field(default=None, max_length=2000)


class CivilRegistrationAuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    audit_id: str
    registration_id: str
    previous_status: str | None
    new_status: str
    actor: str
    note: str | None
    occurred_at: datetime


class LocalGovernmentOfficeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    office_code: str
    office_name: str
    office_type: Literal["MUNICIPAL_CORPORATION", "MUNICIPAL_COMMITTEE", "TOWN_COMMITTEE", "DISTRICT_COUNCIL"]
    district_code: str
    district_name: str
    tehsil_or_town: str
    parent_office_code: str | None
    is_demo: bool
    data_classification: str


CivilRole = Literal[
    "PROVINCIAL_ADMIN", "DISTRICT_ADMIN", "LOCAL_GOV_ADMIN", "REGISTRAR", "AUDITOR",
    "REGISTRATION_OFFICER", "SYSTEM_ADMINISTRATOR", "SECURITY_OFFICER",
    "SERVICE_ADMINISTRATOR", "OBSERVER",
]


class CivilUserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=120)
    subject: str = Field(min_length=3, max_length=160)
    password: str = Field(min_length=12, max_length=256)
    roles: list[CivilRole] = Field(min_length=1)
    district_code: str | None = Field(default=None, max_length=24)
    office_code: str | None = Field(default=None, max_length=40)


class CivilUserStatusUpdate(BaseModel):
    is_active: bool


class CivilUserRolesUpdate(BaseModel):
    roles: list[CivilRole] = Field(min_length=1)


class CivilUserOut(BaseModel):
    user_id: str
    username: str
    subject: str
    roles: list[str]
    is_active: bool
    district_code: str | None
    office_code: str | None


class CivilApiKeyCreate(BaseModel):
    name: str = Field(min_length=3, max_length=120)
    roles: list[Literal[
        "REGISTRATION_OFFICER", "SYSTEM_ADMINISTRATOR", "SECURITY_OFFICER",
        "SERVICE_ADMINISTRATOR", "OBSERVER",
    ]] = Field(min_length=1)


class CivilApiKeyCreated(BaseModel):
    api_key_id: str
    name: str
    key: str
    roles: list[str]


class CivilApiKeyOut(BaseModel):
    api_key_id: str
    name: str
    key_prefix: str
    roles: list[str]
    is_active: bool
    created_at: datetime
    revoked_at: datetime | None
    last_used_at: datetime | None


class CivilApiKeyRolesUpdate(BaseModel):
    roles: list[Literal[
        "REGISTRATION_OFFICER", "SYSTEM_ADMINISTRATOR", "SECURITY_OFFICER",
        "SERVICE_ADMINISTRATOR", "OBSERVER",
    ]] = Field(min_length=1)
