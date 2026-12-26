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
