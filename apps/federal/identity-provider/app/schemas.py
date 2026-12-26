from pydantic import BaseModel, ConfigDict


class CitizenOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    citizen_id: str
    cnic: str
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
    data_classification: str = "SYNTHETIC"


class IdentityVerifyRequest(BaseModel):
    cnic: str


class IdentityVerifyResponse(BaseModel):
    verified: bool
    citizen_id: str | None = None
    identity_status: str
    data_classification: str = "SYNTHETIC"
    message: str
