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
    phone:str|None=Field(default=None,max_length=32); applicant_reference:str=Field(min_length=3,max_length=120)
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
    email:str; phone:str|None; status:str; applicant_reference:str; data_classification:str
    created_at:datetime; updated_at:datetime; owners:list[BusinessOwnerOut]
class PublicBusinessOut(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    registration_number:str; name:str; entity_type:str; registering_authority:str
    jurisdiction_province:str|None; status:Literal["ACTIVE"]; data_classification:str
