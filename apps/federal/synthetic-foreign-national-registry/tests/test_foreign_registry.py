import pytest
from datetime import date
from fastapi.testclient import TestClient
from app import foreign_registry_main as api
@pytest.fixture()
def client(monkeypatch):
 import os
 import psycopg
 database_url=os.environ["FOREIGN_REGISTRY_POSTGRES_TEST_URL"]
 monkeypatch.setattr(api,"DATABASE_URL",database_url)
 monkeypatch.setattr(api,"SECRET","test-secret")
 with psycopg.connect(database_url,autocommit=True) as db:
  db.execute("DROP SCHEMA public CASCADE")
  db.execute("CREATE SCHEMA public")
 monkeypatch.setenv("FOREIGN_REGISTRY_INGRESS_TOKEN","ingress-test-token")
 with TestClient(api.app) as c: yield c
H={"X-Road-Client":"TEST/GOV/PK-DEMO-FEDERAL/HEALTH-IDENTITY","X-Request-ID":"test-correlation","X-Trusted-Ingress-Token":"ingress-test-token"}
def test_passport_and_visa_assertions_are_synthetic_and_linked(client):
 p={"passport_number":"DEMO-VERIFIED","issuing_country":"US"}
 assert client.post("/api/v1/passports/verify",headers=H,json=p).json()["verified"] is True
 v=client.post("/api/v1/visas/verify",headers=H,json={**p,"visa_reference":"DEMO-VISA-001"}).json()
 assert v["visa_status"]=="VALID"
def test_provincial_assertion_is_separate(client):
 p={"registration_reference":"DEMO-REGISTERED","province_code":"SD"}
 assert client.post("/api/v1/provincial-registrations/verify",headers=H,json=p).json()["registration_status"]=="ACTIVE"
def test_provider_rejects_calls_without_xroad_member_context(client):
 p={"passport_number":"DEMO-VERIFIED","issuing_country":"US"}
 assert client.post("/api/v1/passports/verify",json=p).status_code==403
 assert client.post("/api/v1/passports/verify",headers={"X-Road-Client":"UNTRUSTED","X-Trusted-Ingress-Token":"ingress-test-token"},json=p).status_code==403
def test_unknown_synthetic_passport_is_not_verified(client):
 p={"passport_number":"DEMO-NOT-FOUND","issuing_country":"US"}
 assert client.post("/api/v1/passports/verify",headers=H,json=p).json()["verified"] is False

def test_expired_visa_is_reported_by_provider(client):
 p={"passport_number":"DEMO-VERIFIED","issuing_country":"US","visa_reference":"DEMO-VISA-002"}
 result=client.post("/api/v1/visas/verify",headers=H,json=p).json()
 assert result["visa_status"]=="EXPIRED"

def test_valid_xroad_header_without_ingress_token_is_rejected(client):
 p={"passport_number":"DEMO-VERIFIED","issuing_country":"US"}
 assert client.post("/api/v1/passports/verify",headers={"X-Road-Client":"TEST/GOV/PK-DEMO-FEDERAL/HEALTH-IDENTITY"},json=p).status_code==403


def test_native_foreign_national_lifecycle_and_xroad_assertions(client,monkeypatch):
 import time
 import jwt
 from types import SimpleNamespace
 from cryptography.hazmat.primitives.asymmetric import rsa
 private=rsa.generate_private_key(public_exponent=65537,key_size=2048)
 class StubJwks:
  def get_signing_key_from_jwt(self,token): return SimpleNamespace(key=private.public_key())
 monkeypatch.setattr(api,"OIDC_JWKS",StubJwks())
 monkeypatch.setattr(api,"OIDC_ISSUER","https://identity.example.test")
 monkeypatch.setattr(api,"OIDC_AUDIENCE","pakistan-xroad-apis")
 monkeypatch.setattr(api,"oidc_session_is_active",lambda raw:True)
 def auth(role):
  claims={"iss":"https://identity.example.test","aud":"pakistan-xroad-apis","sub":"actor-"+role.lower(),"actor_id":"actor-"+role.lower(),"iat":int(time.time()),"exp":int(time.time())+300,"roles":[role],"foreign_registry_role":role}
  return {"Authorization":"Bearer "+jwt.encode(claims,private,algorithm="RS256")}
 person=client.post("/api/v1/registry/persons",headers=auth("FOREIGN_REGISTRY_OFFICER"),json={
  "display_name":"Synthetic Foreign Resident","date_of_birth":"1990-01-01","nationality":"US"})
 assert person.status_code==201,person.text
 person_ref=person.json()["person_ref"]
 passport=client.post(f"/api/v1/registry/persons/{person_ref}/passports",headers=auth("FOREIGN_REGISTRY_OFFICER"),json={
  "passport_number":"SYN-PASSPORT-ABC1234","issuing_country":"US","issue_date":"2020-01-01","expiry":"2035-12-31"})
 assert passport.status_code==201,passport.text
 passport_query={"passport_number":"SYN-PASSPORT-ABC1234","issuing_country":"US"}
 assert client.post("/api/v1/passports/verify",headers=H,json=passport_query).json()["verified"] is True
 case=client.post("/api/v1/registry/visa-cases",headers=auth("IMMIGRATION_OFFICER"),json={
  "person_ref":person_ref,**passport_query,"category":"WORK","valid_from":date.today().isoformat(),"valid_until":"2030-12-31"})
 assert case.status_code==201,case.text
 duplicate_case=client.post("/api/v1/registry/visa-cases",headers=auth("IMMIGRATION_OFFICER"),json={
  "person_ref":person_ref,**passport_query,"category":"WORK","valid_from":date.today().isoformat(),"valid_until":"2030-12-31"})
 assert duplicate_case.status_code==409
 visa_query={**passport_query,"visa_reference":case.json()["visa_reference"]}
 assert client.post("/api/v1/visas/verify",headers=H,json=visa_query).json()["visa_status"]=="PENDING"
 decision=client.post(f"/api/v1/registry/visa-cases/{case.json()['case_id']}/decision",headers=auth("IMMIGRATION_OFFICER"),json={
  "decision":"APPROVED","reason":"Synthetic eligibility review approved"})
 assert decision.status_code==200 and decision.json()["status"]=="VALID"
 assert client.post("/api/v1/visas/verify",headers=H,json=visa_query).json()["visa_status"]=="VALID"
 registration=client.post("/api/v1/registry/provincial-registrations",headers=auth("PROVINCIAL_REGISTRATION_OFFICER"),json={
  "person_ref":person_ref,**passport_query,"province_code":"SD","valid_from":date.today().isoformat(),"valid_until":"2030-12-31"})
 assert registration.status_code==201,registration.text
 duplicate_registration=client.post("/api/v1/registry/provincial-registrations",headers=auth("PROVINCIAL_REGISTRATION_OFFICER"),json={
  "person_ref":person_ref,**passport_query,"province_code":"SD","valid_from":date.today().isoformat(),"valid_until":"2030-12-31"})
 assert duplicate_registration.status_code==409
 reg_query={"registration_reference":registration.json()["registration_reference"],"province_code":"SD"}
 assert client.post("/api/v1/provincial-registrations/verify",headers=H,json=reg_query).json()["registration_status"]=="ACTIVE"
 passport_suspended=client.post(f"/api/v1/registry/persons/{person_ref}/passports/status",headers=auth("FOREIGN_REGISTRY_OFFICER"),json={
  **passport_query,"action":"SUSPEND","reason":"Synthetic passport security review"})
 assert passport_suspended.status_code==200
 assert client.post("/api/v1/passports/verify",headers=H,json=passport_query).json()["verified"] is False
 assert client.post("/api/v1/visas/verify",headers=H,json=visa_query).json()["visa_status"]=="SUSPENDED"
 assert client.post("/api/v1/provincial-registrations/verify",headers=H,json=reg_query).json()["registration_status"]=="SUSPENDED"
 passport_reinstated=client.post(f"/api/v1/registry/persons/{person_ref}/passports/status",headers=auth("FOREIGN_REGISTRY_OFFICER"),json={
  **passport_query,"action":"REINSTATE","reason":"Synthetic passport review completed"})
 assert passport_reinstated.status_code==200
 assert client.post("/api/v1/visas/verify",headers=H,json=visa_query).json()["visa_status"]=="VALID"
 assert client.post("/api/v1/provincial-registrations/verify",headers=H,json=reg_query).json()["registration_status"]=="ACTIVE"
 suspended=client.post(f"/api/v1/registry/provincial-registrations/{reg_query['registration_reference']}/status",
  headers=auth("PROVINCIAL_REGISTRATION_OFFICER"),json={"action":"SUSPEND","reason":"Synthetic registration review pending"})
 assert suspended.status_code==200 and suspended.json()["status"]=="SUSPENDED"
 assert client.post("/api/v1/provincial-registrations/verify",headers=H,json=reg_query).json()["registration_status"]=="SUSPENDED"
 profile=client.get(f"/api/v1/registry/persons/{person_ref}",headers=auth("REGISTRY_AUDITOR"))
 assert profile.status_code==200 and profile.json()["visa_cases"][0]["status"]=="VALID"
 assert client.get("/api/v1/registry/audit",headers=auth("REGISTRY_AUDITOR")).json()
 assert client.post("/api/v1/registry/persons",headers=auth("IMMIGRATION_OFFICER"),json={
  "display_name":"Unauthorized Synthetic Person","date_of_birth":"1990-01-01","nationality":"US"}).status_code==403
 assert client.post("/api/v1/registry/persons",json={
  "display_name":"Unauthenticated Person","date_of_birth":"1990-01-01","nationality":"US"}).status_code==401

def test_registry_rejects_passport_expired_before_visa_end_date(client,monkeypatch):
 import time
 import jwt
 from types import SimpleNamespace
 from cryptography.hazmat.primitives.asymmetric import rsa
 private=rsa.generate_private_key(public_exponent=65537,key_size=2048)
 class StubJwks:
  def get_signing_key_from_jwt(self,token): return SimpleNamespace(key=private.public_key())
 monkeypatch.setattr(api,"OIDC_JWKS",StubJwks())
 monkeypatch.setattr(api,"OIDC_ISSUER","https://identity.example.test")
 monkeypatch.setattr(api,"OIDC_AUDIENCE","pakistan-xroad-apis")
 monkeypatch.setattr(api,"oidc_session_is_active",lambda raw:True)
 claims={"iss":"https://identity.example.test","aud":"pakistan-xroad-apis","sub":"foreign-officer","iat":int(time.time()),"exp":int(time.time())+300,"roles":["FOREIGN_REGISTRY_OFFICER"],"foreign_registry_role":"FOREIGN_REGISTRY_OFFICER"}
 token={"Authorization":"Bearer "+jwt.encode(claims,private,algorithm="RS256")}
 person=client.post("/api/v1/registry/persons",headers=token,json={"display_name":"Synthetic Resident","date_of_birth":"1990-01-01","nationality":"US"}).json()
 issued=client.post(f"/api/v1/registry/persons/{person['person_ref']}/passports",headers=token,json={
  "passport_number":"SYN-PASSPORT-EXP1234","issuing_country":"US","issue_date":"2020-01-01","expiry":"2027-01-01"})
 assert issued.status_code==201
 immigration_claims={"iss":"https://identity.example.test","aud":"pakistan-xroad-apis","sub":"immigration-officer","iat":int(time.time()),"exp":int(time.time())+300,"roles":["IMMIGRATION_OFFICER"],"foreign_registry_role":"IMMIGRATION_OFFICER"}
 immigration={"Authorization":"Bearer "+jwt.encode(immigration_claims,private,algorithm="RS256")}
 result=client.post("/api/v1/registry/visa-cases",headers=immigration,json={
  "person_ref":person["person_ref"],"passport_number":"SYN-PASSPORT-EXP1234","issuing_country":"US",
  "category":"WORK","valid_from":date.today().isoformat(),"valid_until":"2028-01-01"})
 assert result.status_code==422
 provincial_claims={"iss":"https://identity.example.test","aud":"pakistan-xroad-apis","sub":"provincial-officer","iat":int(time.time()),"exp":int(time.time())+300,"roles":["PROVINCIAL_REGISTRATION_OFFICER"],"foreign_registry_role":"PROVINCIAL_REGISTRATION_OFFICER"}
 provincial={"Authorization":"Bearer "+jwt.encode(provincial_claims,private,algorithm="RS256")}
 registration=client.post("/api/v1/registry/provincial-registrations",headers=provincial,json={
  "person_ref":person["person_ref"],"passport_number":"SYN-PASSPORT-EXP1234","issuing_country":"US",
  "province_code":"SD","valid_from":date.today().isoformat(),"valid_until":"2028-01-01"})
 assert registration.status_code==422


def test_xroad_openapi_exposes_only_the_three_consumer_verification_operations(client):
 schema=client.get("/xroad/openapi.json").json()
 assert set(schema["paths"])=={
  "/api/v1/passports/verify",
  "/api/v1/visas/verify",
  "/api/v1/provincial-registrations/verify",
 }
 assert "/api/v1/registry/persons" not in schema["paths"]
 assert "/api/v1/registry/visa-cases" not in schema["paths"]
 full_schema=client.get("/openapi.json").json()
 assert "/api/v1/registry/persons" in full_schema["paths"]
 assert "/api/v1/registry/visa-cases" in full_schema["paths"]


@pytest.mark.parametrize("invalidated_record", ["passport_suspended", "passport_expired", "person_suspended"])
def test_visa_approval_revalidates_linked_person_and_passport(client,monkeypatch,invalidated_record):
 import time
 import jwt
 from types import SimpleNamespace
 from cryptography.hazmat.primitives.asymmetric import rsa
 private=rsa.generate_private_key(public_exponent=65537,key_size=2048)
 class StubJwks:
  def get_signing_key_from_jwt(self,token): return SimpleNamespace(key=private.public_key())
 monkeypatch.setattr(api,"OIDC_JWKS",StubJwks())
 monkeypatch.setattr(api,"OIDC_ISSUER","https://identity.example.test")
 monkeypatch.setattr(api,"OIDC_AUDIENCE","pakistan-xroad-apis")
 monkeypatch.setattr(api,"oidc_session_is_active",lambda raw:True)
 def auth(role):
  claims={"iss":"https://identity.example.test","aud":"pakistan-xroad-apis","sub":"actor-"+role.lower(),
   "iat":int(time.time()),"exp":int(time.time())+300,"roles":[role],"foreign_registry_role":role}
  return {"Authorization":"Bearer "+jwt.encode(claims,private,algorithm="RS256")}
 person=client.post("/api/v1/registry/persons",headers=auth("FOREIGN_REGISTRY_OFFICER"),json={
  "display_name":"Synthetic Approval Resident","date_of_birth":"1990-01-01","nationality":"US"})
 assert person.status_code==201,person.text
 person_ref=person.json()["person_ref"]
 passport_number="SYN-PASSPORT-APPROVE1"
 passport=client.post(f"/api/v1/registry/persons/{person_ref}/passports",headers=auth("FOREIGN_REGISTRY_OFFICER"),json={
  "passport_number":passport_number,"issuing_country":"US","issue_date":"2020-01-01","expiry":"2035-12-31"})
 assert passport.status_code==201,passport.text
 case=client.post("/api/v1/registry/visa-cases",headers=auth("IMMIGRATION_OFFICER"),json={
  "person_ref":person_ref,"passport_number":passport_number,"issuing_country":"US",
  "category":"WORK","valid_from":date.today().isoformat(),"valid_until":"2030-12-31"})
 assert case.status_code==201,case.text
 passport_fp=api.passport_fingerprint(passport_number,"US")
 with api.connect() as db:
  if invalidated_record=="passport_suspended":
   db.execute("UPDATE foreign_passport_records SET status='SUSPENDED' WHERE passport_fp=?",(passport_fp,))
  elif invalidated_record=="passport_expired":
   db.execute("UPDATE foreign_passport_records SET expiry=? WHERE passport_fp=?",
    ((date.today().replace(year=date.today().year-1)).isoformat(),passport_fp))
  else:
   db.execute("UPDATE foreign_persons SET status='SUSPENDED' WHERE person_ref=?",(person_ref,))
 decision=client.post(f"/api/v1/registry/visa-cases/{case.json()['case_id']}/decision",
  headers=auth("IMMIGRATION_OFFICER"),json={"decision":"APPROVED","reason":"Synthetic approval revalidation test"})
 assert decision.status_code==409,decision.text
 with api.connect() as db:
  stored_case=db.execute("SELECT status FROM foreign_visa_cases WHERE case_id=?",(case.json()["case_id"],)).fetchone()
  stored_assertion=db.execute("SELECT status FROM visa_assertions WHERE visa_fp=?",
   (api.fp("VISA:"+case.json()["visa_reference"]),)).fetchone()
 assert stored_case["status"]=="PENDING"
 assert stored_assertion["status"]=="PENDING"



def test_foreign_person_can_be_suspended_and_reinstated_with_audit(client,monkeypatch):
 import time
 import jwt
 from types import SimpleNamespace
 from cryptography.hazmat.primitives.asymmetric import rsa
 private=rsa.generate_private_key(public_exponent=65537,key_size=2048)
 class StubJwks:
  def get_signing_key_from_jwt(self,token): return SimpleNamespace(key=private.public_key())
 monkeypatch.setattr(api,"OIDC_JWKS",StubJwks())
 monkeypatch.setattr(api,"OIDC_ISSUER","https://identity.example.test")
 monkeypatch.setattr(api,"OIDC_AUDIENCE","pakistan-xroad-apis")
 monkeypatch.setattr(api,"oidc_session_is_active",lambda raw:True)
 def auth(role):
  claims={"iss":"https://identity.example.test","aud":"pakistan-xroad-apis","sub":"actor-"+role.lower(),
   "iat":int(time.time()),"exp":int(time.time())+300,"roles":[role],"foreign_registry_role":role}
  return {"Authorization":"Bearer "+jwt.encode(claims,private,algorithm="RS256")}
 officer=auth("FOREIGN_REGISTRY_OFFICER")
 person=client.post("/api/v1/registry/persons",headers=officer,json={
  "display_name":"Synthetic Status Resident","date_of_birth":"1990-01-01","nationality":"US"})
 assert person.status_code==201,person.text
 person_ref=person.json()["person_ref"]
 passport=client.post(f"/api/v1/registry/persons/{person_ref}/passports",headers=officer,json={
  "passport_number":"SYN-PASSPORT-STATUS1","issuing_country":"US","issue_date":"2020-01-01","expiry":"2035-12-31"})
 assert passport.status_code==201,passport.text
 passport_query={"passport_number":"SYN-PASSPORT-STATUS1","issuing_country":"US"}
 assert client.post("/api/v1/passports/verify",headers=H,json=passport_query).json()["verified"] is True
 endpoint=f"/api/v1/registry/persons/{person_ref}/status"
 payload={"action":"SUSPEND","reason":"Synthetic registry status review"}
 denied=client.post(endpoint,headers=auth("IMMIGRATION_OFFICER"),json=payload)
 assert denied.status_code==403
 suspended=client.post(endpoint,headers=officer,json=payload)
 assert suspended.status_code==200 and suspended.json()["status"]=="SUSPENDED"
 assert client.post("/api/v1/passports/verify",headers=H,json=passport_query).json()["verified"] is False
 repeated=client.post(endpoint,headers=officer,json=payload)
 assert repeated.status_code==409
 reinstated=client.post(endpoint,headers=officer,json={"action":"REINSTATE","reason":"Synthetic registry review completed"})
 assert reinstated.status_code==200 and reinstated.json()["status"]=="ACTIVE"
 assert client.post("/api/v1/passports/verify",headers=H,json=passport_query).json()["verified"] is True
 audit=client.get("/api/v1/registry/audit",headers=auth("REGISTRY_AUDITOR")).json()
 actions=[event["action"] for event in audit]
 assert "FOREIGN_PERSON_SUSPEND" in actions and "FOREIGN_PERSON_REINSTATE" in actions


def test_postgres_connection_translates_parameter_placeholders():
 class FakeConnection:
  def __init__(self):
   self.statements=[]
   self.committed=False
   self.rolled_back=False
   self.closed=False
  def execute(self,statement,parameters=()):
   self.statements.append((statement,parameters))
   return statement
  def commit(self): self.committed=True
  def rollback(self): self.rolled_back=True
  def close(self): self.closed=True
 raw=FakeConnection()
 db=api.PostgresConnection(raw)
 db.execute("SELECT * FROM passport_assertions WHERE passport_fp=?",("a",))
 assert raw.statements[-1]==("SELECT * FROM passport_assertions WHERE passport_fp=%s",("a",))
 db.execute("BEGIN")
 assert raw.statements[-1][0]=="BEGIN"
 with db:
  pass
 assert raw.committed and raw.closed


def test_postgres_connection_rolls_back_on_error():
 class FakeConnection:
  def __init__(self): self.rolled_back=False; self.closed=False
  def commit(self): raise AssertionError("must not commit")
  def rollback(self): self.rolled_back=True
  def close(self): self.closed=True
 raw=FakeConnection()
 try:
  with api.PostgresConnection(raw):
   raise RuntimeError("transaction failure")
 except RuntimeError:
  pass
 assert raw.rolled_back and raw.closed
