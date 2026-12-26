from pydantic import BaseModel, ConfigDict, Field

class IdentityVerifyRequest(BaseModel):
    cnic: str = Field(pattern=r"^\d{5}-\d{7}-\d$")

class IdentityVerifyResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")
    verified: bool
    citizen_id: str | None = None
    identity_status: str
    data_classification: str = "SYNTHETIC"
    message: str
