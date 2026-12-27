"""Independent synthetic foreign-national authority provider for X-Road PoC."""
import hashlib,hmac,json,os,sqlite3,uuid
from contextlib import asynccontextmanager
from datetime import date,datetime,timezone
from secrets import compare_digest
from pathlib import Path
from fastapi import FastAPI,Header,HTTPException,Depends
from pydantic import BaseModel,Field
DB=os.getenv("FOREIGN_REGISTRY_DATABASE","/data/foreign-registry.db")
SECRET=os.getenv("FOREIGN_REGISTRY_FINGERPRINT_SECRET","local-demo-only-change-me")
ALLOWED={"TEST/GOV/PK-DEMO-FEDERAL/HEALTH-IDENTITY"}
def fp(value): return hmac.new(SECRET.encode(),value.strip().upper().encode(),hashlib.sha256).hexdigest()
def connect():
 Path(DB).parent.mkdir(parents=True,exist_ok=True); c=sqlite3.connect(DB,timeout=10); c.row_factory=sqlite3.Row; return c
def init():
 with connect() as d:
  d.executescript("""
  CREATE TABLE IF NOT EXISTS passport_assertions(passport_fp TEXT PRIMARY KEY,country TEXT NOT NULL,expiry TEXT NOT NULL,status TEXT NOT NULL,subject_ref TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS visa_assertions(visa_fp TEXT PRIMARY KEY,passport_fp TEXT NOT NULL,category TEXT NOT NULL,expiry TEXT NOT NULL,status TEXT NOT NULL,visa_ref TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS border_movements(movement_id TEXT PRIMARY KEY,passport_fp TEXT NOT NULL,movement TEXT NOT NULL,occurred_on TEXT NOT NULL,port_code TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS provincial_assertions(reference_fp TEXT PRIMARY KEY,passport_fp TEXT NOT NULL,province_code TEXT NOT NULL,status TEXT NOT NULL,reference TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS xroad_audit(event_id TEXT PRIMARY KEY,caller TEXT NOT NULL,service TEXT NOT NULL,request_id TEXT NOT NULL,decision TEXT NOT NULL,occurred_at TEXT NOT NULL);
  """)
  # Entirely fictional test identities; no real persons, passport numbers or visa records.
  p=fp("PASSPORT:US:DEMO-VERIFIED")
  d.execute("INSERT OR IGNORE INTO passport_assertions VALUES(?,?,?,?,?)",(p,"US","2035-12-31","ACTIVE","FOREIGN-DEMO-0001"))
  d.execute("INSERT OR IGNORE INTO visa_assertions VALUES(?,?,?,?,?,?)",(fp("VISA:DEMO-VISA-001"),p,"BUSINESS","2035-12-31","VALID","VISA-DEMO-0001"))
  d.execute("INSERT OR IGNORE INTO visa_assertions VALUES(?,?,?,?,?,?)",(fp("VISA:DEMO-VISA-002"),p,"VISIT","2020-01-01","VALID","VISA-DEMO-0002"))
  d.execute("INSERT OR IGNORE INTO border_movements VALUES(?,?,?,?,?)",("MOVE-DEMO-001",p,"ENTRY","2026-01-10","KHI"))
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
 passport_number:str=Field(min_length=6,max_length=40)
 issuing_country:str=Field(min_length=2,max_length=3)
class VisaQuery(BaseModel):
 visa_reference:str=Field(min_length=4,max_length=80)
 passport_number:str=Field(min_length=6,max_length=40)
 issuing_country:str=Field(min_length=2,max_length=3)
class ProvinceQuery(BaseModel):
 registration_reference:str=Field(min_length=5,max_length=80)
 province_code:str=Field(pattern=r"^[A-Z]{2,3}$")
@app.get("/health/ready")
def ready():
 with connect() as d:d.execute("SELECT 1")
 return {"status":"ready","classification":"SYNTHETIC","xroad_provider":"PK-DEMO-FOREIGN-REGISTRY"}
@app.get("/xroad/openapi.json",include_in_schema=False)
def xroad_openapi():
 return app.openapi()
@app.post("/api/v1/passports/verify")
def verify_passport(p:PassportQuery,ctx=Depends(caller_context)):
 key=fp("PASSPORT:"+p.issuing_country+":"+p.passport_number)
 with connect() as d: row=d.execute("SELECT country,expiry,status,subject_ref FROM passport_assertions WHERE passport_fp=?",(key,)).fetchone()
 result={"verified":bool(row and row["country"]==p.issuing_country and row["status"]=="ACTIVE" and date.fromisoformat(row["expiry"])>=date.today()),"identity_status":"VERIFIED" if row and row["status"]=="ACTIVE" and date.fromisoformat(row["expiry"])>=date.today() else "NOT_VERIFIED","assertion_source":"SYNTHETIC_FOREIGN_NATIONAL_REGISTRY","data_classification":"SYNTHETIC"}
 audit(ctx,"PassportVerification","ALLOW" if result["verified"] else "NOT_FOUND")
 return result
@app.post("/api/v1/visas/verify")
def verify_visa(p:VisaQuery,ctx=Depends(caller_context)):
 passport_fp=fp("PASSPORT:"+p.issuing_country+":"+p.passport_number)
 with connect() as d: row=d.execute("SELECT category,expiry,status FROM visa_assertions WHERE visa_fp=? AND passport_fp=?",(fp("VISA:"+p.visa_reference),passport_fp)).fetchone()
 status="UNKNOWN" if not row else ("EXPIRED" if date.fromisoformat(row["expiry"])<date.today() else row["status"])
 result={"visa_status":status,"visa_category":row["category"] if row else None,"visa_expiry":row["expiry"] if row else None,"assertion_source":"SYNTHETIC_VISA_REGISTRY","data_classification":"SYNTHETIC"}
 audit(ctx,"VisaStatusVerification",status)
 return result
@app.post("/api/v1/provincial-registrations/verify")
def verify_province(p:ProvinceQuery,ctx=Depends(caller_context)):
 with connect() as d: row=d.execute("SELECT status FROM provincial_assertions WHERE reference_fp=? AND province_code=?",(fp("PROV:"+p.province_code+":"+p.registration_reference),p.province_code)).fetchone()
 status=row["status"] if row else "NOT_FOUND"
 audit(ctx,"ProvincialForeignerRegistration",status)
 return {"province_code":p.province_code,"registration_status":status,"assertion_source":"SYNTHETIC_PROVINCIAL_REGISTRATION_REGISTRY","data_classification":"SYNTHETIC"}
@app.get("/api/v1/border-movements")
def movements(passport_number:str,issuing_country:str,ctx=Depends(caller_context)):
 key=fp("PASSPORT:"+issuing_country+":"+passport_number)
 with connect() as d: rows=d.execute("SELECT movement,occurred_on,port_code FROM border_movements WHERE passport_fp=? ORDER BY occurred_on DESC LIMIT 20",(key,)).fetchall()
 audit(ctx,"BorderMovementHistory","ALLOW")
 return {"movements":[dict(r) for r in rows],"data_classification":"SYNTHETIC"}
