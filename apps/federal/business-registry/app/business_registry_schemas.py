from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator
EntityType=Literal["PRIVATE_LIMITED","SINGLE_MEMBER_COMPANY","PUBLIC_LIMITED","SECTION_42_COMPANY","FOREIGN_COMPANY","LIMITED_LIABILITY_PARTNERSHIP","PARTNERSHIP_FIRM","SOLE_PROPRIETORSHIP"]
Province=Literal["PUNJAB","SINDH","KHYBER_PAKHTUNKHWA","BALOCHISTAN","ISLAMABAD_CAPITAL_TERRITORY","GILGIT_BALTISTAN","AZAD_JAMMU_AND_KASHMIR"]
class BusinessOwnerCreate(BaseModel):
    full_name:str=Field(min_length=2,max_length=160)
    identity_reference:str=Field(min_length=3,max_length=80,description="Synthetic identity reference only; never submit a real CNIC.")
    role:Literal["DIRECTOR","SHAREHOLDER","PARTNER","PROPRIETOR","BENEFICIAL_OWNER","AUTHORIZED_REPRESENTATIVE"]
    ownership_percent:int=Field(default=0,ge=0,le=100)
    is_beneficial_owner:bool=False
class BusinessCreate(BaseModel):
    name:str=Field(min_length=3,max_length=200); entity_type:EntityType; jurisdiction_province:Province|None=None
    registered_address:str=Field(min_length=5,max_length=500); district:str|None=Field(default=None,max_length=100)
    business_activity:str=Field(min_length=3,max_length=500); email:str=Field(min_length=5,max_length=254)
    phone:str|None=Field(default=None,max_length=32); applicant_reference:str|None=Field(default=None,min_length=3,max_length=120)
    owners:list[BusinessOwnerCreate]=Field(min_length=1,max_length=100)
    @model_validator(mode="after")
    def validate_ownership(self):
        if self.entity_type=="SINGLE_MEMBER_COMPANY" and len([o for o in self.owners if o.role=="SHAREHOLDER"])!=1: raise ValueError("A single-member company requires exactly one shareholder.")
        if self.entity_type=="SOLE_PROPRIETORSHIP" and len([o for o in self.owners if o.role=="PROPRIETOR"])!=1: raise ValueError("A sole proprietorship requires exactly one proprietor.")
        if self.entity_type=="PARTNERSHIP_FIRM" and len([o for o in self.owners if o.role=="PARTNER"])<2: raise ValueError("A partnership firm requires at least two partners.")
        return self
class BusinessWorkflowAction(BaseModel):
    action:Literal["UNDER_REVIEW","ACTIVE","REJECTED","SUSPENDED","DISSOLVED"]
    note:str|None=Field(default=None,max_length=2000)
class BusinessOwnerOut(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    full_name:str; identity_reference:str; role:str; ownership_percent:int; is_beneficial_owner:bool
class BusinessOut(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    business_id:str; registration_number:str|None; name:str; entity_type:str; registering_authority:str
    jurisdiction_province:str|None; registered_address:str; district:str|None; business_activity:str
    email:str; phone:str|None; authorized_share_capital:int|None; paid_up_share_capital:int|None; currency:str; status:str; applicant_reference:str; data_classification:str
    created_at:datetime; updated_at:datetime; owners:list[BusinessOwnerOut]
class PublicBusinessOut(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    registration_number:str; name:str; entity_type:str; registering_authority:str
    jurisdiction_province:str|None; status:Literal["ACTIVE"]; data_classification:str

FilingType=Literal["ANNUAL_RETURN","DIRECTOR_CHANGE","REGISTERED_OFFICE_CHANGE","SHARE_ALLOTMENT","CHARGE_REGISTRATION","BENEFICIAL_OWNERSHIP_UPDATE","ACCOUNTS_FILING","DISSOLUTION_NOTICE"]
class StatutoryFilingCreate(BaseModel):
    filing_type:FilingType
    reporting_period:str|None=Field(default=None,min_length=4,max_length=20)
    details:dict[str,object]=Field(default_factory=dict,description="Synthetic filing metadata only; do not attach real identity or confidential records.")
    submitted_by:str|None=Field(default=None,min_length=3,max_length=120)
class StatutoryFilingDecision(BaseModel):
    decision:Literal["ACCEPTED","REJECTED"]
    registrar_note:str|None=Field(default=None,max_length=2000)
class StatutoryFilingOut(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    filing_id:str
    business_id:str
    filing_type:str
    reporting_period:str|None
    details:dict[str,object]
    status:Literal["SUBMITTED","ACCEPTED","REJECTED"]
    submitted_by:str
    registrar_note:str|None
    created_at:datetime
    decided_at:datetime|None

class OwnershipChangeCreate(BaseModel):
    owners:list[BusinessOwnerCreate]=Field(min_length=1,max_length=100)
    authorized_share_capital:int|None=Field(default=None,ge=0)
    paid_up_share_capital:int|None=Field(default=None,ge=0)
    currency:Literal["PKR"]="PKR"
    reason:str=Field(min_length=5,max_length=1000)
    submitted_by:str|None=Field(default=None,min_length=3,max_length=120)
    @model_validator(mode="after")
    def validate_capital_and_shares(self):
        if self.authorized_share_capital is not None and self.paid_up_share_capital is not None and self.paid_up_share_capital>self.authorized_share_capital:
            raise ValueError("Paid-up share capital cannot exceed authorized share capital.")
        shareholders=[o for o in self.owners if o.role=="SHAREHOLDER"]
        if shareholders and sum(o.ownership_percent for o in shareholders)!=100:
            raise ValueError("Shareholder ownership percentages must total exactly 100.")
        return self
class OwnershipChangeDecision(BaseModel):
    decision:Literal["ACCEPTED","REJECTED"]
    registrar_note:str|None=Field(default=None,max_length=2000)
class OwnershipChangeOut(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    change_id:str
    business_id:str
    previous_owners:list[dict[str,object]]
    proposed_owners:list[dict[str,object]]
    authorized_share_capital:int|None
    paid_up_share_capital:int|None
    currency:str
    reason:str
    status:Literal["SUBMITTED","ACCEPTED","REJECTED"]
    submitted_by:str
    registrar_note:str|None
    created_at:datetime
    decided_at:datetime|None


class RegistrarCredentialCreate(BaseModel):
    registrar_id:str=Field(min_length=3,max_length=120)
    authority:Literal["FEDERAL_SECP","PROVINCIAL_REGISTRAR"]
    province:Province|None=None
    roles:list[Literal["REGISTRAR","SUPERVISOR","AUDITOR"]]=Field(min_length=1)
    expires_at:datetime|None=None
    @model_validator(mode="after")
    def validate_scope_and_expiry(self):
        if self.authority=="PROVINCIAL_REGISTRAR" and self.province is None:
            raise ValueError("Provincial registrar credentials require a province.")
        if self.authority=="FEDERAL_SECP" and self.province is not None:
            raise ValueError("Federal SECP credentials cannot specify a province.")
        if self.expires_at is not None:
            if self.expires_at.tzinfo is None or self.expires_at.utcoffset() is None:
                raise ValueError("Credential expiry must include a timezone.")
            if self.expires_at<=datetime.now().astimezone():
                raise ValueError("Credential expiry must be in the future.")
        if len(set(self.roles))!=len(self.roles):
            raise ValueError("Credential roles must be unique.")
        return self
class RegistrarCredentialIssued(BaseModel):
    credential_id:str
    registrar_id:str
    authority:str
    province:str|None
    roles:list[str]
    api_key:str
    expires_at:datetime|None
class RegistrarCredentialOut(BaseModel):
    credential_id:str
    registrar_id:str
    authority:str
    province:str|None
    roles:list[str]
    created_at:datetime
    expires_at:datetime|None
    revoked_at:datetime|None
    revoked_by:str|None=None
    created_by:str
