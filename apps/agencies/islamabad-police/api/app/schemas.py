from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

Category = Literal["GENERAL", "LOST_PROPERTY", "PROPERTY_CONCERN", "PUBLIC_SAFETY", "POLICE_CONDUCT", "TRAFFIC", "OTHER"]
Status = Literal["RECEIVED", "UNDER_REVIEW", "ASSIGNED", "AWAITING_INFORMATION", "RESOLVED", "CLOSED"]

class ComplaintCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: Category
    description: str = Field(min_length=10, max_length=4000)
    area_label: str | None = Field(default=None, max_length=120)

class ComplaintOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    complaint_id: str
    reference: str
    category: str
    description: str
    area_label: str | None
    status: str
    created_at: datetime
    updated_at: datetime

class StaffComplaintOut(ComplaintOut):
    citizen_subject: str
    assigned_unit: str | None

class CitizenTimelineEntry(BaseModel):
    event: str
    status: str | None
    occurred_at: datetime

class AssignmentChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    unit: str = Field(min_length=2, max_length=80)
    note: str | None = Field(default=None, max_length=500)

class StatusChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Status
    note: str | None = Field(default=None, max_length=500)
