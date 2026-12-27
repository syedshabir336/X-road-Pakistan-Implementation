"""Independent synthetic foreign-national authority provider for X-Road PoC."""
import base64,copy,hashlib,hmac,json,os,sqlite3,uuid,urllib.parse,urllib.request
from contextlib import asynccontextmanager
from datetime import date,datetime,timezone
from secrets import compare_digest
from pathlib import Path
from fastapi import FastAPI,Header,HTTPException,Depends
from pydantic import BaseModel,Field
import jwt
DB=os.getenv("FOREIGN_REGISTRY_DATABASE","/data/foreign-registry.db")
DATABASE_URL=os.getenv("FOREIGN_REGISTRY_DATABASE_URL","").strip()
SECRET=os.getenv("FOREIGN_REGISTRY_FINGERPRINT_SECRET","local-demo-only-change-me")
ALLOWED={"TEST/GOV/PK-DEMO-FEDERAL/HEALTH-IDENTITY"}
OIDC_ISSUER=os.getenv("OIDC_ISSUER","http://localhost:8088/oidc")
OIDC_AUDIENCE=os.getenv("OIDC_API_AUDIENCE","pakistan-xroad-apis")
OIDC_JWKS_URL=os.getenv("OIDC_JWKS_URL","http://oidc-provider:8000/.well-known/jwks.json")
OIDC_JWKS=jwt.PyJWKClient(OIDC_JWKS_URL,cache_keys=True,lifespan=300)
OIDC_INTROSPECTION_REQUIRED=os.getenv("OIDC_INTROSPECTION_REQUIRED","true").lower()=="true"
OIDC_INTROSPECTION_URL=os.getenv("OIDC_INTROSPECTION_URL","http://oidc-provider:8000/introspect")
OIDC_INTROSPECTION_CLIENT_ID=os.getenv("OIDC_INTROSPECTION_CLIENT_ID","")
OIDC_INTROSPECTION_CLIENT_SECRET=os.getenv("OIDC_INTROSPECTION_CLIENT_SECRET","")
def fp(value): return hmac.new(SECRET.encode(),value.strip().upper().encode(),hashlib.sha256).hexdigest()
class PostgresCompatConnection:
 """Small DB-API compatibility layer for the provider's SQLite-style queries."""
 def __init__(self,connection):
  self.connection=connection
 def __enter__(self):
  return self
 def __exit__(self,exc_type,exc_value,traceback):
  try:
   if exc_type is None: self.connection.commit()
   else: self.connection.rollback()
  finally:
   self.connection.close()
 def execute(self,sql,parameters=()):
  ignore_insert=sql.lstrip().upper().startswith("INSERT OR IGNORE INTO")
  statement=sql.replace("?","%s")
  if ignore_insert:
   marker="INSERT OR IGNORE INTO"
   position=statement.upper().find(marker)
   statement=statement[:position]+"INSERT INTO"+statement[position+len(marker):]
   statement=statement.rstrip().rstrip(";")+" ON CONFLICT DO NOTHING"
  if statement.strip().upper()=="BEGIN IMMEDIATE":
   statement="BEGIN"
  return self.connection.execute(statement,parameters)
 def executescript(self,script):
  for statement in script.split(";"):
   if statement.strip(): self.execute(statement)
  return None

def connect():
 if DATABASE_URL:
  if not DATABASE_URL.startswith(("postgresql://","postgres://")):
   raise RuntimeError("FOREIGN_REGISTRY_DATABASE_URL must use a PostgreSQL URL.")
  import psycopg
  from psycopg.rows import dict_row
  connection=psycopg.connect(DATABASE_URL,row_factory=dict_row,connect_timeout=10)
  return PostgresCompatConnection(connection)
 Path(DB).parent.mkdir(parents=True,exist_ok=True)
 c=sqlite3.connect(DB,timeout=10)
 c.row_factory=sqlite3.Row
 return c
def init():
 with connect() as d:
  d.executescript("""
  CREATE TABLE IF NOT EXISTS passport_assertions(passport_fp TEXT PRIMARY KEY,country TEXT NOT NULL,expiry TEXT NOT NULL,status TEXT NOT NULL,subject_ref TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS visa_assertions(visa_fp TEXT PRIMARY KEY,passport_fp TEXT NOT NULL,category TEXT NOT NULL,expiry TEXT NOT NULL,status TEXT NOT NULL,visa_ref TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS provincial_assertions(reference_fp TEXT PRIMARY KEY,passport_fp TEXT NOT NULL,province_code TEXT NOT NULL,status TEXT NOT NULL,reference TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS xroad_audit(event_id TEXT PRIMARY KEY,caller TEXT NOT NULL,service TEXT NOT NULL,request_id TEXT NOT NULL,decision TEXT NOT NULL,occurred_at TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS foreign_persons(person_ref TEXT PRIMARY KEY,display_name TEXT NOT NULL,date_of_birth TEXT NOT NULL,nationality TEXT NOT NULL,status TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS foreign_passport_records(passport_fp TEXT PRIMARY KEY,person_ref TEXT NOT NULL,issuing_country TEXT NOT NULL,issue_date TEXT NOT NULL,expiry TEXT NOT NULL,status TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS foreign_visa_cases(case_id TEXT PRIMARY KEY,visa_fp TEXT UNIQUE NOT NULL,visa_ref TEXT UNIQUE NOT NULL,person_ref TEXT NOT NULL,passport_fp TEXT NOT NULL,category TEXT NOT NULL,valid_from TEXT NOT NULL,valid_until TEXT NOT NULL,status TEXT NOT NULL,submitted_by TEXT NOT NULL,decided_by TEXT,decision_reason TEXT,created_at TEXT NOT NULL,decided_at TEXT);
  CREATE TABLE IF NOT EXISTS foreign_provincial_records(registration_fp TEXT PRIMARY KEY,registration_ref TEXT UNIQUE NOT NULL,person_ref TEXT NOT NULL,passport_fp TEXT NOT NULL,province_code TEXT NOT NULL,valid_from TEXT NOT NULL,valid_until TEXT NOT NULL,status TEXT NOT NULL,issued_by TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,decision_reason TEXT);
  CREATE TABLE IF NOT EXISTS foreign_registry_audit(event_id TEXT PRIMARY KEY,actor_id TEXT NOT NULL,action TEXT NOT NULL,resource_type TEXT NOT NULL,resource_id TEXT NOT NULL,details_json TEXT NOT NULL,occurred_at TEXT NOT NULL);
  """)
  # Entirely fictional test identities; no real persons, passport numbers or visa records.
  p=fp("PASSPORT:US:DEMO-VERIFIED")
  d.execute("INSERT OR IGNORE INTO passport_assertions VALUES(?,?,?,?,?)",(p,"US","2035-12-31","ACTIVE","FOREIGN-DEMO-0001"))
  d.execute("INSERT OR IGNORE INTO visa_assertions VALUES(?,?,?,?,?,?)",(fp("VISA:DEMO-VISA-001"),p,"BUSINESS","2035-12-31","VALID","VISA-DEMO-0001"))
  d.execute("INSERT OR IGNORE INTO visa_assertions VALUES(?,?,?,?,?,?)",(fp("VISA:DEMO-VISA-002"),p,"VISIT","2020-01-01","VALID","VISA-DEMO-0002"))
  d.execute("INSERT OR IGNORE INTO provincial_assertions VALUES(?,?,?,?,?)",(fp("PROV:SD:DEMO-REGISTERED"),p,"SD","ACTIVE","REG-DEMO-SD-001"))
def caller_context(xroad_client:str|None=Header(default=None,alias="X-Road-Client"),request_id:str|None=Header(default=None,alias="X-Request-ID"),ingress_token:str|None=Header(default=None,alias="X-Trusted-Ingress-Token")):
 expected=os.getenv("FOREIGN_REGISTRY_INGRESS_TOKEN","")
 if not expected or not ingress_token or not compare_digest(expected,ingress_token):
  raise HTTPException(403,detail="Request did not pass the authenticated X-Road ingress.")
 if not xroad_client or xroad_client not in ALLOWED: raise HTTPException(403,detail="Caller is not on the foreign-national registry X-Road allow-list.")
 return {"caller":xroad_client,"request_id":request_id or str(uuid.uuid4())}
def audit(ctx,service,decision):
 with connect() as d:d.execute("INSERT INTO xroad_audit VALUES(?,?,?,?,?,?)",(str(uuid.uuid4()),ctx["caller"],service,ctx["request_id"],decision,datetime.now(timezone.utc).isoformat()))
@asynccontextmanager
async def lifespan(_): init(); yield
app=FastAPI(title="Synthetic Foreign National Registry — X-Road Provider",version="0.1.0",description="Fictional passport, visa, border movement and provincial registration assertions. Synthetic data only.",lifespan=lifespan)
class PassportQuery(BaseModel):
 passport_number:str=Field(min_length=6,max_length=40,pattern=r"^(DEMO-[A-Z0-9-]{4,30}|SYN-PASSPORT-[A-Z0-9-]{4,32})$")
 issuing_country:str=Field(min_length=2,max_length=3,pattern=r"^[A-Z]{2,3}$")
class VisaQuery(BaseModel):
 visa_reference:str=Field(min_length=4,max_length=80,pattern=r"^(DEMO-VISA-[A-Z0-9-]{3,20}|SYN-VISA-[A-Z0-9-]{4,20})$")
 passport_number:str=Field(min_length=6,max_length=40,pattern=r"^(DEMO-[A-Z0-9-]{4,30}|SYN-PASSPORT-[A-Z0-9-]{4,32})$")
 issuing_country:str=Field(min_length=2,max_length=3,pattern=r"^[A-Z]{2,3}$")
class ProvinceQuery(BaseModel):
 registration_reference:str=Field(min_length=5,max_length=80,pattern=r"^(DEMO-REGISTERED|SYN-REG-[A-Z0-9-]{8,20})$")
 province_code:str=Field(pattern=r"^[A-Z]{2,3}$")
@app.get("/health/ready")
def ready():
 with connect() as d:d.execute("SELECT 1")
 return {"status":"ready","classification":"SYNTHETIC","xroad_provider":"PK-DEMO-FOREIGN-REGISTRY"}
@app.get("/xroad/openapi.json",include_in_schema=False)
def xroad_openapi():
 schema=copy.deepcopy(app.openapi())
 allowed={"/api/v1/passports/verify","/api/v1/visas/verify","/api/v1/provincial-registrations/verify"}
 schema["paths"]={path:operation for path,operation in schema.get("paths",{}).items() if path in allowed}
 return schema
@app.post("/api/v1/passports/verify")
def verify_passport(p:PassportQuery,ctx=Depends(caller_context)):
 key=fp("PASSPORT:"+p.issuing_country+":"+p.passport_number)
 with connect() as d: row=d.execute("SELECT country,expiry,status,subject_ref FROM passport_assertions WHERE passport_fp=?",(key,)).fetchone()
 person_active=True
 if row:
  with connect() as d:
   person=d.execute("SELECT status FROM foreign_persons WHERE person_ref=?",(row["subject_ref"],)).fetchone()
  if person and person["status"]!="ACTIVE": person_active=False
 valid=bool(row and row["country"]==p.issuing_country and row["status"]=="ACTIVE" and date.fromisoformat(row["expiry"])>=date.today() and person_active)
 result={"verified":valid,"identity_status":"VERIFIED" if valid else "NOT_VERIFIED","assertion_source":"SYNTHETIC_FOREIGN_NATIONAL_REGISTRY","data_classification":"SYNTHETIC"}
 audit(ctx,"PassportVerification","ALLOW" if result["verified"] else "NOT_FOUND")
 return result
@app.post("/api/v1/visas/verify")
def verify_visa(p:VisaQuery,ctx=Depends(caller_context)):
 passport_fp=fp("PASSPORT:"+p.issuing_country+":"+p.passport_number)
 with connect() as d: row=d.execute("SELECT category,expiry,status FROM visa_assertions WHERE visa_fp=? AND passport_fp=?",(fp("VISA:"+p.visa_reference),passport_fp)).fetchone()
 status="UNKNOWN" if not row else ("EXPIRED" if date.fromisoformat(row["expiry"])<date.today() else row["status"])
 if row:
  with connect() as d:
   person=d.execute("SELECT p.status,v.passport_fp,v.valid_from FROM foreign_visa_cases v JOIN foreign_persons p ON p.person_ref=v.person_ref WHERE v.visa_fp=?",(fp("VISA:"+p.visa_reference),)).fetchone()
   passport=d.execute("SELECT status,expiry FROM foreign_passport_records WHERE passport_fp=?",(person["passport_fp"],)).fetchone() if person else None
  if person and person["status"]!="ACTIVE": status="SUSPENDED"
  if person and person["valid_from"]>date.today().isoformat() and status=="VALID": status="NOT_YET_VALID"
  if passport and (passport["status"]!="ACTIVE" or date.fromisoformat(passport["expiry"])<date.today()): status="SUSPENDED"
 result={"visa_status":status,"visa_category":row["category"] if row else None,"visa_expiry":row["expiry"] if row else None,"assertion_source":"SYNTHETIC_VISA_REGISTRY","data_classification":"SYNTHETIC"}
 audit(ctx,"VisaStatusVerification",status)
 return result
@app.post("/api/v1/provincial-registrations/verify")
def verify_province(p:ProvinceQuery,ctx=Depends(caller_context)):
 with connect() as d: row=d.execute("SELECT status FROM provincial_assertions WHERE reference_fp=? AND province_code=?",(fp("PROV:"+p.province_code+":"+p.registration_reference),p.province_code)).fetchone()
 status=row["status"] if row else "NOT_FOUND"
 if row:
  with connect() as d:
   record=d.execute("SELECT valid_from,valid_until,person_ref,passport_fp FROM foreign_provincial_records WHERE registration_fp=?",(fp("PROV:"+p.province_code+":"+p.registration_reference),)).fetchone()
   person=d.execute("SELECT status FROM foreign_persons WHERE person_ref=?",(record["person_ref"],)).fetchone() if record else None
   passport=d.execute("SELECT status,expiry FROM foreign_passport_records WHERE passport_fp=?",(record["passport_fp"],)).fetchone() if record else None
  if record and status=="ACTIVE" and date.fromisoformat(record["valid_from"])>date.today(): status="NOT_YET_VALID"
  if record and status=="ACTIVE" and date.fromisoformat(record["valid_until"])<date.today(): status="EXPIRED"
  if person and person["status"]!="ACTIVE": status="SUSPENDED"
  if passport and (passport["status"]!="ACTIVE" or date.fromisoformat(passport["expiry"])<date.today()): status="SUSPENDED"
 audit(ctx,"ProvincialForeignerRegistration",status)
 return {"province_code":p.province_code,"registration_status":status,"assertion_source":"SYNTHETIC_PROVINCIAL_REGISTRATION_REGISTRY","data_classification":"SYNTHETIC"}


def oidc_session_is_active(raw: str) -> bool:
 if not OIDC_INTROSPECTION_REQUIRED: return True
 if not OIDC_INTROSPECTION_CLIENT_ID or not OIDC_INTROSPECTION_CLIENT_SECRET: return False
 try:
  credentials=base64.b64encode((OIDC_INTROSPECTION_CLIENT_ID+":"+OIDC_INTROSPECTION_CLIENT_SECRET).encode()).decode()
  body=urllib.parse.urlencode({"token":raw}).encode()
  request=urllib.request.Request(OIDC_INTROSPECTION_URL,data=body,headers={"Authorization":"Basic "+credentials,"Content-Type":"application/x-www-form-urlencoded","Accept":"application/json"})
  with urllib.request.urlopen(request,timeout=2) as response:
   if response.headers.get("Content-Type","").split(";",1)[0].strip().lower()!="application/json": return False
   payload=response.read(65537)
   if len(payload)>65536: return False
   result=json.loads(payload.decode("utf-8"))
  return isinstance(result,dict) and result.get("active") is True
 except Exception:
  return False

class RegistryActor:
 def __init__(self,actor_id,role):
  self.actor_id=actor_id
  self.role=role

REGISTRY_ROLES={"FOREIGN_REGISTRY_OFFICER","IMMIGRATION_OFFICER","PROVINCIAL_REGISTRATION_OFFICER","REGISTRY_AUDITOR"}

def registry_actor(authorization: str|None=Header(default=None)):
 if not authorization or not authorization.startswith("Bearer "):
  raise HTTPException(401,detail="Bearer authentication required.")
 raw=authorization[7:].strip()
 try:
  key=OIDC_JWKS.get_signing_key_from_jwt(raw).key
  claims=jwt.decode(raw,key,algorithms=["RS256"],issuer=OIDC_ISSUER,audience=OIDC_AUDIENCE,options={"require":["exp","iat","sub","iss","aud"]})
  if not oidc_session_is_active(raw): raise ValueError("Inactive OIDC session")
 except Exception as exc:
  raise HTTPException(401,detail="First-party OIDC access token validation failed.") from exc
 roles=claims.get("roles",[])
 role=claims.get("foreign_registry_role")
 if not isinstance(roles,list) or role not in REGISTRY_ROLES or role not in roles:
  raise HTTPException(403,detail="A valid foreign-registry role claim is required.")
 actor_id=claims.get("actor_id") or claims.get("sub")
 if not isinstance(actor_id,str) or not actor_id:
  raise HTTPException(403,detail="Registry actor identity is missing.")
 return RegistryActor(actor_id,role)

def require_registry_role(*roles):
 def dependency(actor:RegistryActor=Depends(registry_actor)):
  if actor.role not in roles:
   raise HTTPException(403,detail="Insufficient foreign-registry permissions.")
  return actor
 return dependency

def registry_audit(actor,action,resource_type,resource_id,details=None):
 with connect() as d:
  d.execute("INSERT INTO foreign_registry_audit VALUES(?,?,?,?,?,?,?)",(str(uuid.uuid4()),actor.actor_id,action,resource_type,resource_id,json.dumps(details or {},sort_keys=True),datetime.now(timezone.utc).isoformat()))

def passport_fingerprint(passport_number,issuing_country):
 return fp("PASSPORT:"+issuing_country+":"+passport_number)

def active_person_passport(person_ref,passport_number,issuing_country):
 key=passport_fingerprint(passport_number,issuing_country)
 with connect() as d:
  person=d.execute("SELECT status FROM foreign_persons WHERE person_ref=?",(person_ref,)).fetchone()
  passport=d.execute("SELECT expiry,status FROM foreign_passport_records WHERE passport_fp=? AND person_ref=?",(key,person_ref)).fetchone()
 if not person: raise HTTPException(404,detail="Foreign-national record not found.")
 if person["status"]!="ACTIVE": raise HTTPException(409,detail="Foreign-national record is not active.")
 if not passport or passport["status"]!="ACTIVE" or date.fromisoformat(passport["expiry"])<date.today():
  raise HTTPException(422,detail="An active, unexpired passport record is required.")
 return key,passport

class PersonCreate(BaseModel):
 display_name:str=Field(min_length=2,max_length=160)
 date_of_birth:date
 nationality:str=Field(pattern=r"^[A-Z]{2,3}$")

class PassportIssue(BaseModel):
 passport_number:str=Field(pattern=r"^SYN-PASSPORT-[A-Z0-9-]{4,32}$")
 issuing_country:str=Field(pattern=r"^[A-Z]{2,3}$")
 issue_date:date
 expiry:date

class VisaCaseCreate(BaseModel):
 person_ref:str=Field(min_length=8,max_length=64)
 passport_number:str=Field(pattern=r"^SYN-PASSPORT-[A-Z0-9-]{4,32}$")
 issuing_country:str=Field(pattern=r"^[A-Z]{2,3}$")
 category:str=Field(min_length=2,max_length=32,pattern=r"^[A-Z][A-Z0-9_]*$")
 valid_from:date
 valid_until:date

class VisaDecision(BaseModel):
 decision:str=Field(pattern=r"^(APPROVED|REJECTED)$")
 reason:str=Field(min_length=8,max_length=500)

class ProvincialRegistrationCreate(BaseModel):
 person_ref:str=Field(min_length=8,max_length=64)
 passport_number:str=Field(pattern=r"^SYN-PASSPORT-[A-Z0-9-]{4,32}$")
 issuing_country:str=Field(pattern=r"^[A-Z]{2,3}$")
 province_code:str=Field(pattern=r"^[A-Z]{2,3}$")
 valid_from:date
 valid_until:date

class RegistrationStatusChange(BaseModel):
 action:str=Field(pattern=r"^(SUSPEND|REINSTATE|CLOSE)$")
 reason:str=Field(min_length=8,max_length=500)

@app.post("/api/v1/registry/persons",status_code=201)
def create_foreign_person(payload:PersonCreate,actor:RegistryActor=Depends(require_registry_role("FOREIGN_REGISTRY_OFFICER"))):
 if not payload.display_name.strip() or payload.date_of_birth>=date.today(): raise HTTPException(422,detail="A name and a past date of birth are required.")
 now=datetime.now(timezone.utc).isoformat()
 person_ref="SYN-FN-"+uuid.uuid4().hex[:20].upper()
 with connect() as d:
  d.execute("INSERT INTO foreign_persons VALUES(?,?,?,?,?,?,?)",(person_ref,payload.display_name.strip(),payload.date_of_birth.isoformat(),payload.nationality,"ACTIVE",now,now))
 registry_audit(actor,"FOREIGN_PERSON_REGISTERED","foreign_person",person_ref,{"nationality":payload.nationality})
 return {"person_ref":person_ref,"status":"ACTIVE","data_classification":"SYNTHETIC"}

@app.post("/api/v1/registry/persons/{person_ref}/passports",status_code=201)
def issue_foreign_passport(person_ref:str,payload:PassportIssue,actor:RegistryActor=Depends(require_registry_role("FOREIGN_REGISTRY_OFFICER"))):
 if payload.issue_date>date.today() or payload.expiry<date.today() or payload.expiry<=payload.issue_date: raise HTTPException(422,detail="Passport dates are invalid.")
 key=passport_fingerprint(payload.passport_number,payload.issuing_country)
 now=datetime.now(timezone.utc).isoformat()
 with connect() as d:
  person=d.execute("SELECT status FROM foreign_persons WHERE person_ref=?",(person_ref,)).fetchone()
  if not person: raise HTTPException(404,detail="Foreign-national record not found.")
  if person["status"]!="ACTIVE": raise HTTPException(409,detail="Foreign-national record is not active.")
  if d.execute("SELECT 1 FROM foreign_passport_records WHERE passport_fp=?",(key,)).fetchone(): raise HTTPException(409,detail="Passport is already registered.")
  d.execute("INSERT INTO foreign_passport_records VALUES(?,?,?,?,?,?,?,?)",(key,person_ref,payload.issuing_country,payload.issue_date.isoformat(),payload.expiry.isoformat(),"ACTIVE",now,now))
  d.execute("INSERT INTO passport_assertions VALUES(?,?,?,?,?)",(key,payload.issuing_country,payload.expiry.isoformat(),"ACTIVE",person_ref))
 registry_audit(actor,"FOREIGN_PASSPORT_RECORDED","passport",key,{"person_ref":person_ref,"issuing_country":payload.issuing_country,"expiry":payload.expiry.isoformat()})
 return {"person_ref":person_ref,"issuing_country":payload.issuing_country,"issue_date":payload.issue_date,"expiry":payload.expiry,"status":"ACTIVE","data_classification":"SYNTHETIC"}

@app.get("/api/v1/registry/persons/{person_ref}")
def get_foreign_person(person_ref:str,actor:RegistryActor=Depends(require_registry_role("FOREIGN_REGISTRY_OFFICER","IMMIGRATION_OFFICER","PROVINCIAL_REGISTRATION_OFFICER","REGISTRY_AUDITOR"))):
 with connect() as d:
  person=d.execute("SELECT * FROM foreign_persons WHERE person_ref=?",(person_ref,)).fetchone()
  if not person: raise HTTPException(404,detail="Foreign-national record not found.")
  passports=d.execute("SELECT issuing_country,issue_date,expiry,status FROM foreign_passport_records WHERE person_ref=? ORDER BY issue_date DESC",(person_ref,)).fetchall()
  visas=d.execute("SELECT case_id,visa_ref,category,valid_from,valid_until,status,decision_reason,created_at,decided_at FROM foreign_visa_cases WHERE person_ref=? ORDER BY created_at DESC",(person_ref,)).fetchall()
  registrations=d.execute("SELECT registration_ref,province_code,valid_from,valid_until,status,decision_reason FROM foreign_provincial_records WHERE person_ref=? ORDER BY created_at DESC",(person_ref,)).fetchall()
 registry_audit(actor,"FOREIGN_PERSON_VIEWED","foreign_person",person_ref)
 return {"person_ref":person["person_ref"],"display_name":person["display_name"],"date_of_birth":person["date_of_birth"],"nationality":person["nationality"],"status":person["status"],"passports":[dict(x) for x in passports],"visa_cases":[dict(x) for x in visas],"provincial_registrations":[dict(x) for x in registrations],"data_classification":"SYNTHETIC"}

@app.post("/api/v1/registry/visa-cases",status_code=201)
def create_visa_case(payload:VisaCaseCreate,actor:RegistryActor=Depends(require_registry_role("IMMIGRATION_OFFICER"))):
 if payload.valid_from<date.today() or payload.valid_until<=payload.valid_from: raise HTTPException(422,detail="Visa validity dates are invalid.")
 passport_fp,passport=active_person_passport(payload.person_ref,payload.passport_number,payload.issuing_country)
 if payload.valid_until>date.fromisoformat(passport["expiry"]): raise HTTPException(422,detail="Visa cannot extend beyond passport expiry.")
 case_id=str(uuid.uuid4()); visa_ref="SYN-VISA-"+uuid.uuid4().hex[:16].upper(); visa_fp=fp("VISA:"+visa_ref); now=datetime.now(timezone.utc).isoformat()
 with connect() as d:
  pending=d.execute("SELECT 1 FROM foreign_visa_cases WHERE passport_fp=? AND category=? AND status='PENDING' LIMIT 1",(passport_fp,payload.category)).fetchone()
  if pending: raise HTTPException(409,detail="A pending visa case already exists for this passport and category.")
  d.execute("INSERT INTO foreign_visa_cases VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",(case_id,visa_fp,visa_ref,payload.person_ref,passport_fp,payload.category,payload.valid_from.isoformat(),payload.valid_until.isoformat(),"PENDING",actor.actor_id,None,None,now,None))
  d.execute("INSERT INTO visa_assertions VALUES(?,?,?,?,?,?)",(visa_fp,passport_fp,payload.category,payload.valid_until.isoformat(),"PENDING",visa_ref))
 registry_audit(actor,"VISA_CASE_SUBMITTED","visa_case",case_id,{"person_ref":payload.person_ref,"visa_ref":visa_ref,"category":payload.category})
 return {"case_id":case_id,"visa_reference":visa_ref,"status":"PENDING","data_classification":"SYNTHETIC"}

@app.get("/api/v1/registry/visa-cases")
def list_visa_cases(status:str|None=None,limit:int=20,offset:int=0,actor:RegistryActor=Depends(require_registry_role("IMMIGRATION_OFFICER","FOREIGN_REGISTRY_OFFICER","REGISTRY_AUDITOR"))):
 if limit<1 or limit>100 or offset<0: raise HTTPException(422,detail="Pagination bounds are invalid.")
 with connect() as d:
  if status:
   rows=d.execute("SELECT case_id,visa_ref,person_ref,category,valid_from,valid_until,status,decision_reason,created_at,decided_at FROM foreign_visa_cases WHERE status=? ORDER BY created_at DESC LIMIT ? OFFSET ?",(status,limit,offset)).fetchall()
  else:
   rows=d.execute("SELECT case_id,visa_ref,person_ref,category,valid_from,valid_until,status,decision_reason,created_at,decided_at FROM foreign_visa_cases ORDER BY created_at DESC LIMIT ? OFFSET ?",(limit,offset)).fetchall()
 registry_audit(actor,"VISA_CASES_LISTED","visa_case_collection","all",{"status":status,"limit":limit,"offset":offset})
 return [dict(x) for x in rows]

@app.post("/api/v1/registry/visa-cases/{case_id}/decision")
def decide_visa_case(case_id:str,payload:VisaDecision,actor:RegistryActor=Depends(require_registry_role("IMMIGRATION_OFFICER"))):
 now=datetime.now(timezone.utc).isoformat()
 with connect() as d:
  # Serialize decisions so concurrent officers cannot both decide the same pending case.
  d.execute("BEGIN IMMEDIATE")
  row=d.execute("SELECT * FROM foreign_visa_cases WHERE case_id=?",(case_id,)).fetchone()
  if not row: raise HTTPException(404,detail="Visa case not found.")
  if row["status"]!="PENDING": raise HTTPException(409,detail="Visa case has already been decided.")
  target="VALID" if payload.decision=="APPROVED" else "REJECTED"
  if payload.decision=="APPROVED":
   person=d.execute("SELECT status FROM foreign_persons WHERE person_ref=?",(row["person_ref"],)).fetchone()
   passport=d.execute("SELECT status,expiry FROM foreign_passport_records WHERE passport_fp=? AND person_ref=?",(row["passport_fp"],row["person_ref"])).fetchone()
   if not person or person["status"]!="ACTIVE":
    raise HTTPException(409,detail="Visa cannot be approved because the foreign-national record is not active.")
   if not passport or passport["status"]!="ACTIVE" or date.fromisoformat(passport["expiry"])<date.today():
    raise HTTPException(409,detail="Visa cannot be approved without an active, unexpired linked passport.")
   if date.fromisoformat(row["valid_until"])<date.today():
    raise HTTPException(409,detail="Visa validity period has already ended.")
   if date.fromisoformat(row["valid_until"])>date.fromisoformat(passport["expiry"]):
    raise HTTPException(409,detail="Visa validity cannot extend beyond the linked passport expiry.")
  updated=d.execute("UPDATE foreign_visa_cases SET status=?,decided_by=?,decision_reason=?,decided_at=? WHERE case_id=? AND status='PENDING'",(target,actor.actor_id,payload.reason,now,case_id))
  if updated.rowcount!=1:
   raise HTTPException(409,detail="Visa case has already been decided.")
  d.execute("UPDATE visa_assertions SET status=? WHERE visa_fp=?",(target,row["visa_fp"]))
 registry_audit(actor,"VISA_CASE_"+payload.decision,"visa_case",case_id,{"reason":payload.reason,"visa_ref":row["visa_ref"]})
 return {"case_id":case_id,"visa_reference":row["visa_ref"],"status":target,"decided_by":actor.actor_id,"decided_at":now}

@app.post("/api/v1/registry/provincial-registrations",status_code=201)
def create_provincial_registration(payload:ProvincialRegistrationCreate,actor:RegistryActor=Depends(require_registry_role("PROVINCIAL_REGISTRATION_OFFICER"))):
 if payload.valid_from<date.today() or payload.valid_until<=payload.valid_from: raise HTTPException(422,detail="Registration validity dates are invalid.")
 passport_fp,passport=active_person_passport(payload.person_ref,payload.passport_number,payload.issuing_country)
 if payload.valid_until>date.fromisoformat(passport["expiry"]): raise HTTPException(422,detail="Registration cannot extend beyond passport expiry.")
 registration_ref="SYN-REG-"+uuid.uuid4().hex[:16].upper(); registration_fp=fp("PROV:"+payload.province_code+":"+registration_ref); now=datetime.now(timezone.utc).isoformat()
 with connect() as d:
  existing=d.execute("SELECT 1 FROM foreign_provincial_records WHERE person_ref=? AND province_code=? AND status IN ('ACTIVE','SUSPENDED') AND valid_until>=? LIMIT 1",(payload.person_ref,payload.province_code,date.today().isoformat())).fetchone()
  if existing: raise HTTPException(409,detail="An active provincial registration already exists for this person and province.")
  d.execute("INSERT INTO foreign_provincial_records VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",(registration_fp,registration_ref,payload.person_ref,passport_fp,payload.province_code,payload.valid_from.isoformat(),payload.valid_until.isoformat(),"ACTIVE",actor.actor_id,now,now,None))
  d.execute("INSERT INTO provincial_assertions VALUES(?,?,?,?,?)",(registration_fp,passport_fp,payload.province_code,"ACTIVE",registration_ref))
 registry_audit(actor,"PROVINCIAL_FOREIGNER_REGISTERED","provincial_registration",registration_ref,{"person_ref":payload.person_ref,"province_code":payload.province_code})
 return {"registration_reference":registration_ref,"person_ref":payload.person_ref,"province_code":payload.province_code,"status":"ACTIVE","valid_until":payload.valid_until,"data_classification":"SYNTHETIC"}

@app.post("/api/v1/registry/provincial-registrations/{registration_ref}/status")
def change_provincial_registration_status(registration_ref:str,payload:RegistrationStatusChange,actor:RegistryActor=Depends(require_registry_role("PROVINCIAL_REGISTRATION_OFFICER","FOREIGN_REGISTRY_OFFICER"))):
 transitions={"SUSPEND":("ACTIVE","SUSPENDED"),"REINSTATE":("SUSPENDED","ACTIVE"),"CLOSE":(("ACTIVE","SUSPENDED"),"CLOSED")}
 now=datetime.now(timezone.utc).isoformat()
 with connect() as d:
  row=d.execute("SELECT * FROM foreign_provincial_records WHERE registration_ref=?",(registration_ref,)).fetchone()
  if not row: raise HTTPException(404,detail="Provincial registration not found.")
  expected,target=transitions[payload.action]
  if row["status"] not in ((expected,) if isinstance(expected,str) else expected): raise HTTPException(409,detail="Invalid registration status transition.")
  d.execute("UPDATE foreign_provincial_records SET status=?,updated_at=?,decision_reason=? WHERE registration_ref=?",(target,now,payload.reason,registration_ref))
  d.execute("UPDATE provincial_assertions SET status=? WHERE reference_fp=?",(target,row["registration_fp"]))
 registry_audit(actor,"PROVINCIAL_REGISTRATION_"+payload.action,"provincial_registration",registration_ref,{"reason":payload.reason,"from_status":row["status"],"to_status":target})
 return {"registration_reference":registration_ref,"status":target,"updated_at":now}

@app.get("/api/v1/registry/audit")
def list_registry_audit(limit:int=100,offset:int=0,actor:RegistryActor=Depends(require_registry_role("REGISTRY_AUDITOR","FOREIGN_REGISTRY_OFFICER"))):
 if limit<1 or limit>500 or offset<0: raise HTTPException(422,detail="Pagination bounds are invalid.")
 with connect() as d:
  rows=d.execute("SELECT event_id,actor_id,action,resource_type,resource_id,details_json,occurred_at FROM foreign_registry_audit ORDER BY occurred_at DESC LIMIT ? OFFSET ?",(limit,offset)).fetchall()
 return [dict(x) for x in rows]


class PassportStatusChange(BaseModel):
 passport_number:str=Field(pattern=r"^SYN-PASSPORT-[A-Z0-9-]{4,32}$")
 issuing_country:str=Field(pattern=r"^[A-Z]{2,3}$")
 action:str=Field(pattern=r"^(SUSPEND|REINSTATE|REVOKE)$")
 reason:str=Field(min_length=8,max_length=500)

@app.post("/api/v1/registry/persons/{person_ref}/passports/status")
def change_passport_status(person_ref:str,payload:PassportStatusChange,actor:RegistryActor=Depends(require_registry_role("FOREIGN_REGISTRY_OFFICER"))):
 key=passport_fingerprint(payload.passport_number,payload.issuing_country)
 with connect() as d:
  person=d.execute("SELECT status FROM foreign_persons WHERE person_ref=?",(person_ref,)).fetchone()
  row=d.execute("SELECT status,expiry FROM foreign_passport_records WHERE passport_fp=? AND person_ref=?",(key,person_ref)).fetchone()
  if not person or not row: raise HTTPException(404,detail="Passport record not found.")
  transitions={"SUSPEND":("ACTIVE","SUSPENDED"),"REINSTATE":("SUSPENDED","ACTIVE"),"REVOKE":(("ACTIVE","SUSPENDED"),"REVOKED")}
  expected,target=transitions[payload.action]
  allowed=(expected,) if isinstance(expected,str) else expected
  if row["status"] not in allowed: raise HTTPException(409,detail="Invalid passport status transition.")
  if payload.action=="REINSTATE" and (person["status"]!="ACTIVE" or date.fromisoformat(row["expiry"])<date.today()):
   raise HTTPException(409,detail="Only an active person's unexpired passport can be reinstated.")
  now=datetime.now(timezone.utc).isoformat()
  d.execute("UPDATE foreign_passport_records SET status=?,updated_at=? WHERE passport_fp=?",(target,now,key))
  d.execute("UPDATE passport_assertions SET status=? WHERE passport_fp=?",(target,key))
 registry_audit(actor,"PASSPORT_"+payload.action,"passport",key,{"person_ref":person_ref,"reason":payload.reason,"status":target})
 return {"person_ref":person_ref,"status":target,"updated_at":now}


class PersonStatusChange(BaseModel):
 action:str=Field(pattern=r"^(SUSPEND|REINSTATE)$")
 reason:str=Field(min_length=8,max_length=500)

@app.post("/api/v1/registry/persons/{person_ref}/status")
def change_foreign_person_status(person_ref:str,payload:PersonStatusChange,actor:RegistryActor=Depends(require_registry_role("FOREIGN_REGISTRY_OFFICER"))):
 transitions={"SUSPEND":("ACTIVE","SUSPENDED"),"REINSTATE":("SUSPENDED","ACTIVE")}
 expected,target=transitions[payload.action]
 now=datetime.now(timezone.utc).isoformat()
 with connect() as d:
  d.execute("BEGIN IMMEDIATE")
  person=d.execute("SELECT status FROM foreign_persons WHERE person_ref=?",(person_ref,)).fetchone()
  if not person: raise HTTPException(404,detail="Foreign-national record not found.")
  if person["status"]!=expected: raise HTTPException(409,detail="Invalid foreign-national status transition.")
  updated=d.execute("UPDATE foreign_persons SET status=?,updated_at=? WHERE person_ref=? AND status=?",(target,now,person_ref,expected))
  if updated.rowcount!=1: raise HTTPException(409,detail="Foreign-national status changed concurrently; retry the request.")
 registry_audit(actor,"FOREIGN_PERSON_"+payload.action,"foreign_person",person_ref,{"reason":payload.reason,"from_status":expected,"to_status":target})
 return {"person_ref":person_ref,"status":target,"updated_at":now,"data_classification":"SYNTHETIC"}
