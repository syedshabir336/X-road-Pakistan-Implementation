"""Synthetic-only National Health Identity registry; no live NADRA/FIA connectivity."""
import base64, urllib.parse, urllib.request
import hashlib, hmac, json, os, re, sqlite3, uuid, httpx, jwt
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from fastapi import FastAPI, Depends, Header, HTTPException
from pydantic import BaseModel, Field

DB=os.getenv("NHI_DATABASE","/data/nhi.db")
PEPPER=os.getenv("NHI_FINGERPRINT_SECRET","")
OIDC_REQUIRED=os.getenv("OIDC_REQUIRED","false").lower()=="true"
OIDC_ISSUER=os.getenv("OIDC_ISSUER","http://localhost:8088/oidc")
OIDC_AUDIENCE=os.getenv("OIDC_API_AUDIENCE","pakistan-xroad-apis")
OIDC_JWKS_URL=os.getenv("OIDC_JWKS_URL","http://oidc-provider:8000/.well-known/jwks.json")
OIDC_JWKS=jwt.PyJWKClient(OIDC_JWKS_URL,cache_keys=True,lifespan=300)
OIDC_INTROSPECTION_REQUIRED=os.getenv("OIDC_INTROSPECTION_REQUIRED","false").lower()=="true"
OIDC_INTROSPECTION_URL=os.getenv("OIDC_INTROSPECTION_URL","http://oidc-provider:8000/introspect")
OIDC_INTROSPECTION_CLIENT_ID=os.getenv("OIDC_INTROSPECTION_CLIENT_ID","")
OIDC_INTROSPECTION_CLIENT_SECRET=os.getenv("OIDC_INTROSPECTION_CLIENT_SECRET","")
def oidc_session_is_active(raw):
    if not OIDC_INTROSPECTION_REQUIRED: return True
    if not OIDC_INTROSPECTION_CLIENT_ID or not OIDC_INTROSPECTION_CLIENT_SECRET: return False
    try:
        credentials=base64.b64encode((OIDC_INTROSPECTION_CLIENT_ID+":"+OIDC_INTROSPECTION_CLIENT_SECRET).encode()).decode()
        body=urllib.parse.urlencode({"token":raw}).encode()
        request=urllib.request.Request(OIDC_INTROSPECTION_URL,data=body,headers={"Authorization":"Basic "+credentials,"Content-Type":"application/x-www-form-urlencoded","Accept":"application/json"})
        with urllib.request.urlopen(request,timeout=2) as response:
            content_type=response.headers.get("Content-Type","").split(";",1)[0].strip().lower()
            if content_type!="application/json": return False
            payload=response.read(65537)
            if len(payload)>65536: return False
            result=json.loads(payload.decode("utf-8"))
        if not isinstance(result,dict): return False
        return result.get("active") is True
    except Exception: return False
DOC_TYPES={"CNIC","NICOP","CRC","POC","PASSPORT","ALIEN_REGISTRATION"}
def now(): return datetime.now(timezone.utc)
def iso(): return now().isoformat()
def connect():
    Path(DB).parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(DB,timeout=10); c.row_factory=sqlite3.Row; c.execute("PRAGMA foreign_keys=ON"); return c
def init():
    if len(PEPPER.encode("utf-8"))<32 or PEPPER in {"local-demo-only-change-me","change-me","test"}:
        raise RuntimeError("NHI_FINGERPRINT_SECRET must be a unique high-entropy secret of at least 32 bytes.")
    with connect() as d:
        d.executescript("""
        CREATE TABLE IF NOT EXISTS identities(npi TEXT PRIMARY KEY,person_type TEXT NOT NULL,display_name TEXT NOT NULL,date_of_birth TEXT,identity_status TEXT NOT NULL,created_at TEXT NOT NULL,temporary INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS documents(document_id TEXT PRIMARY KEY,npi TEXT NOT NULL REFERENCES identities(npi),document_type TEXT NOT NULL,issuing_country TEXT NOT NULL,fingerprint TEXT NOT NULL UNIQUE,last_four TEXT,document_expiry TEXT,verification_status TEXT NOT NULL,verified_at TEXT,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS foreign_status(npi TEXT PRIMARY KEY REFERENCES identities(npi),visa_reference_fingerprint TEXT,visa_category TEXT,visa_expiry TEXT,visa_status TEXT NOT NULL,checked_at TEXT,source TEXT NOT NULL,passport_status TEXT NOT NULL DEFAULT 'PENDING');
        CREATE TABLE IF NOT EXISTS provincial_registrations(npi TEXT NOT NULL REFERENCES identities(npi),province_code TEXT NOT NULL,reference_fingerprint TEXT NOT NULL,registration_status TEXT NOT NULL,checked_at TEXT,source TEXT NOT NULL,PRIMARY KEY(npi,province_code));
        CREATE TABLE IF NOT EXISTS crosswalks(npi TEXT NOT NULL REFERENCES identities(npi),system TEXT NOT NULL,external_subject TEXT NOT NULL,created_at TEXT NOT NULL,PRIMARY KEY(system,external_subject),UNIQUE(npi,system));
        CREATE TABLE IF NOT EXISTS audit(event_id TEXT PRIMARY KEY,npi TEXT,actor TEXT NOT NULL,action TEXT NOT NULL,outcome TEXT NOT NULL,occurred_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS ix_documents_npi ON documents(npi);
        """)
        columns={row[1] for row in d.execute("PRAGMA table_info(foreign_status)").fetchall()}
        if "passport_status" not in columns:
            d.execute("ALTER TABLE foreign_status ADD COLUMN passport_status TEXT NOT NULL DEFAULT 'PENDING'")
def credentials(env):
    try:
        x=json.loads(os.getenv(env) or "{}")
        if not isinstance(x,dict): raise ValueError()
        return x
    except ValueError: raise HTTPException(503,detail=f"{env} must be a JSON object.")
def bearer(value):
    if not value or not value.startswith("Bearer "): raise HTTPException(401,detail="Bearer authentication required.")
    return value[7:]
def verified_claims(auth):
    raw=bearer(auth)
    try:
        key=OIDC_JWKS.get_signing_key_from_jwt(raw).key
        claims=jwt.decode(raw,key,algorithms=["RS256"],issuer=OIDC_ISSUER,audience=OIDC_AUDIENCE,options={"require":["exp","iat","sub","iss","aud"]})
        if not oidc_session_is_active(raw): raise ValueError("Inactive OIDC session")
        return claims
    except Exception as exc:
        raise HTTPException(401,detail="OIDC access token validation failed.") from exc
def registrar(auth:str|None=Header(default=None,alias="Authorization")):
    if OIDC_REQUIRED:
        claims=verified_claims(auth)
        roles=claims.get("roles")
        if not isinstance(roles,list) or not all(isinstance(role,str) for role in roles) or "REGISTRAR" not in roles: raise HTTPException(403,detail="Identity registrar role required.")
        return claims.get("actor_id") or claims["sub"]
    actor=credentials("NHI_REGISTRAR_TOKENS").get(bearer(auth))
    roles=actor.get("roles") if isinstance(actor,dict) else None
    if not isinstance(actor,dict) or not actor.get("actor_id") or not isinstance(roles,list) or not all(isinstance(role,str) for role in roles) or "REGISTRAR" not in roles: raise HTTPException(401,detail="Authorized identity registrar required.")
    return actor["actor_id"]
def patient(auth:str|None=Header(default=None,alias="Authorization")):
    if OIDC_REQUIRED:
        claims=verified_claims(auth)
        npi=claims.get("npi")
        roles=claims.get("roles")
        if not isinstance(roles,list) or not all(isinstance(role,str) for role in roles) or "PATIENT" not in roles or not isinstance(npi,str) or not npi.startswith("npi-demo-"): 
            raise HTTPException(403,detail="Patient role and NPI claim required.")
        return npi
    npi=credentials("NHI_PATIENT_TOKENS").get(bearer(auth))
    if not isinstance(npi,str) or not npi.startswith("npi-demo-"): raise HTTPException(401,detail="Patient authentication failed.")
    return npi
def fingerprint(value):
    return hmac.new(PEPPER.encode(),value.strip().upper().encode(),hashlib.sha256).hexdigest()
def xroad_post(env,payload):
    url=os.getenv(env,"").strip()
    client_id=os.getenv("NHI_XROAD_CLIENT_ID","").strip()
    if not url or not client_id: raise HTTPException(503,detail="Foreign-national verification is unavailable until the internal X-Road consumer is configured.")
    headers={"Accept":"application/json","X-Road-Client":client_id,"X-Request-ID":str(uuid.uuid4())}
    try:
        with httpx.Client(verify=True,trust_env=False,timeout=httpx.Timeout(10,connect=5),follow_redirects=False) as client:
            response=client.post(url,json=payload,headers=headers); response.raise_for_status()
            data=response.json()
            if not isinstance(data,dict): raise ValueError("Invalid X-Road response")
            return data
    except (httpx.HTTPError,ValueError) as exc:
        raise HTTPException(502,detail="Internal X-Road foreign-national service request failed.") from exc

def audit(npi,actor,action,outcome="SUCCESS"):
    with connect() as d:d.execute("INSERT INTO audit VALUES(?,?,?,?,?,?)",(str(uuid.uuid4()),npi,actor,action,outcome,iso()))
def create_identity(kind,name,dob,doc_type,doc_no,country,expiry,temporary=False):
    if doc_type not in DOC_TYPES: raise HTTPException(422,detail="Unsupported identity document type.")
    if not doc_no.startswith("DEMO-"): raise HTTPException(422,detail="Only synthetic DEMO- document values are accepted.")
    fp=fingerprint(doc_type+":"+country+":"+doc_no)
    npi="npi-demo-"+uuid.uuid4().hex
    try:
        with connect() as d:
            d.execute("INSERT INTO identities VALUES(?,?,?,?,?,?,?)",(npi,kind,name,dob,"TEMPORARY" if temporary else "PENDING",iso(),int(temporary)))
            d.execute("INSERT INTO documents VALUES(?,?,?,?,?,?,?,'PENDING',NULL,?)",(str(uuid.uuid4()),npi,doc_type,country,fp,doc_no[-4:],expiry,iso()))
    except sqlite3.IntegrityError: raise HTTPException(409,detail="This synthetic identity document is already registered.")
    return npi
@asynccontextmanager
async def lifespan(_): init(); yield
app=FastAPI(title="Pakistan National Health Identity Registry (Synthetic)",version="0.1.0",description="Synthetic NPI registry with a local citizen fixture and project-owned foreign-national services called through the X-Road consumer Security Server. No live government integration.",lifespan=lifespan)
class CitizenIn(BaseModel):
    full_name:str=Field(min_length=2,max_length=160)
    date_of_birth:str=Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    document_type:str
    document_number:str=Field(min_length=8,max_length=40)
    issuing_country:str="PK"
    document_expiry:str|None=Field(default=None,pattern=r"^\d{4}-\d{2}-\d{2}$")
class ForeignerIn(BaseModel):
    full_name:str=Field(min_length=2,max_length=160)
    date_of_birth:str|None=Field(default=None,pattern=r"^\d{4}-\d{2}-\d{2}$")
    passport_number:str=Field(min_length=6,max_length=40)
    passport_country:str=Field(min_length=2,max_length=3)
    passport_expiry:str=Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    visa_reference:str=Field(min_length=4,max_length=80)
    visa_category:str=Field(min_length=2,max_length=80)
    visa_expiry:str=Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
class TemporaryIn(BaseModel):
    full_name:str=Field(min_length=2,max_length=160)
    date_of_birth:str|None=None
    reason:str=Field(min_length=3,max_length=200)
class ProvincialRegistrationIn(BaseModel):
    province_code:str=Field(pattern=r"^[A-Z]{2,3}$")
    registration_reference:str=Field(min_length=5,max_length=80)
class CrosswalkIn(BaseModel):
    system:str=Field(pattern=r"^(HEALTH_EXCHANGE|HOSPITAL_EHR)$")
    external_subject:str=Field(pattern=r"^demo-[A-Za-z0-9-]{3,80}$")
@app.get("/health")
def health(): return {"status":"ok","classification":"SYNTHETIC"}
@app.get("/health/ready")
def ready():
    try:
        with connect() as d:d.execute("SELECT 1")
    except sqlite3.Error: raise HTTPException(503,detail="Identity database unavailable.")
    return {"status":"ready","classification":"SYNTHETIC"}
@app.post("/api/v1/identities/citizens",status_code=201)
def register_citizen(p:CitizenIn,actor:str=Depends(registrar)):
    if p.document_type not in {"CNIC","NICOP","CRC","POC"}: raise HTTPException(422,detail="Citizen pathway accepts CNIC, NICOP, CRC or POC.")
    npi=create_identity("CITIZEN",p.full_name,p.date_of_birth,p.document_type,p.document_number,p.issuing_country,p.document_expiry)
    audit(npi,actor,"CITIZEN_REGISTERED")
    return {"npi":npi,"person_type":"CITIZEN","identity_status":"PENDING","verification_required":True,"data_classification":"SYNTHETIC"}
@app.post("/api/v1/identities/foreigners",status_code=201)
def register_foreigner(p:ForeignerIn,actor:str=Depends(registrar)):
    passport=xroad_post("NHI_XROAD_PASSPORT_VERIFY_URL",{"passport_number":p.passport_number,"issuing_country":p.passport_country})
    visa=xroad_post("NHI_XROAD_VISA_VERIFY_URL",{"passport_number":p.passport_number,"issuing_country":p.passport_country,"visa_reference":p.visa_reference})
    passport_status=passport.get("identity_status","NOT_VERIFIED")
    visa_status=visa.get("visa_status","UNKNOWN")
    npi=create_identity("FOREIGN_NATIONAL",p.full_name,p.date_of_birth,"PASSPORT",p.passport_number,p.passport_country,p.passport_expiry)
    with connect() as d:
        d.execute("INSERT INTO foreign_status(npi,visa_reference_fingerprint,visa_category,visa_expiry,visa_status,checked_at,source,passport_status) VALUES(?,?,?,?,?,?,?,?)",(npi,fingerprint("VISA:"+p.visa_reference),visa.get("visa_category") or p.visa_category,visa.get("visa_expiry") or p.visa_expiry,visa_status,iso(),"XROAD_SYNTHETIC_FOREIGN_NATIONAL_REGISTRY",passport_status))
        d.execute("UPDATE identities SET identity_status=? WHERE npi=?",(passport_status,npi))
        d.execute("UPDATE documents SET verification_status=?,verified_at=? WHERE npi=?",(passport_status,iso(),npi))
    audit(npi,actor,"FOREIGNER_REGISTERED_VIA_XROAD")
    return {"npi":npi,"person_type":"FOREIGN_NATIONAL","identity_status":passport_status,"visa_status":visa_status,"verification_required":passport_status!="VERIFIED" or visa_status!="VALID","verification_source":"INTERNAL_XROAD_SYNTHETIC_REGISTRY","data_classification":"SYNTHETIC"}
@app.post("/api/v1/identities/temporary",status_code=201)
def temporary(p:TemporaryIn,actor:str=Depends(registrar)):
    npi="npi-demo-"+uuid.uuid4().hex
    with connect() as d:d.execute("INSERT INTO identities VALUES(?,?,?,?,?,?,1)",(npi,"UNKNOWN",p.full_name,p.date_of_birth,"TEMPORARY",iso()))
    audit(npi,actor,"TEMPORARY_IDENTITY_CREATED")
    return {"npi":npi,"identity_status":"TEMPORARY","reason":p.reason,"care_access_unaffected":True,"data_classification":"SYNTHETIC"}
@app.post("/api/v1/identities/{npi}/verify")
def verify(npi:str,actor:str=Depends(registrar)):
    with connect() as d:
        person=d.execute("SELECT * FROM identities WHERE npi=?",(npi,)).fetchone()
        if not person: raise HTTPException(404,detail="Identity not found.")
        doc=d.execute("SELECT * FROM documents WHERE npi=?",(npi,)).fetchone()
        if not doc: raise HTTPException(409,detail="Temporary identity has no document to verify.")
        visa=None
        if person["person_type"]=="FOREIGN_NATIONAL":
            v=d.execute("SELECT * FROM foreign_status WHERE npi=?",(npi,)).fetchone()
            status=v["passport_status"]
            visa={"visa_status":v["visa_status"],"visa_expiry":v["visa_expiry"],"verification_source":"INTERNAL_XROAD_SYNTHETIC_VISA_REGISTRY"}
        else:
            verified=doc["fingerprint"]==fingerprint(doc["document_type"]+":"+doc["issuing_country"]+":DEMO-VERIFIED")
            doc_expiry=datetime.fromisoformat(doc["document_expiry"]).date() if doc["document_expiry"] else None
            status="EXPIRED" if verified and doc_expiry and doc_expiry<now().date() else ("VERIFIED" if verified else "FAILED")
        d.execute("UPDATE documents SET verification_status=?,verified_at=? WHERE document_id=?",(status,iso(),doc["document_id"]))
        d.execute("UPDATE identities SET identity_status=? WHERE npi=?",(status,npi))
    audit(npi,actor,"IDENTITY_VERIFICATION_"+status)
    return {"npi":npi,"identity_status":status,"visa":visa,"verification_mode":"INTERNAL_XROAD_SYNTHETIC_AUTHORITIES" if person["person_type"]=="FOREIGN_NATIONAL" else "LOCAL_SYNTHETIC_CITIZEN_FIXTURE","notice":"Synthetic result from the project's local citizen fixture or internal X-Road demonstration members; not an official government verification."}
@app.post("/api/v1/identities/{npi}/provincial-registrations",status_code=201)
def add_provincial_registration(npi:str,p:ProvincialRegistrationIn,actor:str=Depends(registrar)):
    if not p.registration_reference.startswith("DEMO-"): raise HTTPException(422,detail="Only synthetic provincial registration references are accepted.")
    assertion=xroad_post("NHI_XROAD_PROVINCIAL_VERIFY_URL",{"registration_reference":p.registration_reference,"province_code":p.province_code})
    registration_status=assertion.get("registration_status","NOT_FOUND")
    with connect() as d:
        person=d.execute("SELECT person_type FROM identities WHERE npi=?",(npi,)).fetchone()
        if not person: raise HTTPException(404,detail="Identity not found.")
        if person["person_type"]!="FOREIGN_NATIONAL": raise HTTPException(422,detail="Provincial foreigner registration applies only to foreign-national profiles.")
        try:d.execute("INSERT INTO provincial_registrations VALUES(?,?,?,?,?,?)",(npi,p.province_code,fingerprint(p.province_code+":"+p.registration_reference),registration_status,iso(),"XROAD_SYNTHETIC_PROVINCIAL_REGISTRY"))
        except sqlite3.IntegrityError: raise HTTPException(409,detail="A provincial registration for this province already exists.")
    audit(npi,actor,"PROVINCIAL_REGISTRATION_"+registration_status)
    return {"npi":npi,"province_code":p.province_code,"registration_status":registration_status,"verification_source":"INTERNAL_XROAD_SYNTHETIC_PROVINCIAL_REGISTRY","data_classification":"SYNTHETIC"}
@app.get("/api/v1/me")
def me(npi:str=Depends(patient)):
    with connect() as d:
        p=d.execute("SELECT npi,person_type,display_name,date_of_birth,identity_status,temporary,created_at FROM identities WHERE npi=?",(npi,)).fetchone()
        if not p: raise HTTPException(404,detail="Patient identity not found.")
        docs=d.execute("SELECT document_type,issuing_country,last_four,document_expiry,verification_status FROM documents WHERE npi=?",(npi,)).fetchall()
        v=d.execute("SELECT visa_category,visa_expiry,visa_status FROM foreign_status WHERE npi=?",(npi,)).fetchone()
        provinces=d.execute("SELECT province_code,registration_status,checked_at,source FROM provincial_registrations WHERE npi=?",(npi,)).fetchall()
        links=d.execute("SELECT system,external_subject,created_at FROM crosswalks WHERE npi=? ORDER BY system",(npi,)).fetchall()
    audit(npi,"patient:"+npi,"PATIENT_PROFILE_VIEWED")
    return {"identity":dict(p),"documents":[dict(x) for x in docs],"foreign_status":dict(v) if v else None,"provincial_registrations":[dict(x) for x in provinces],"linked_health_systems":[dict(x) for x in links],"data_classification":"SYNTHETIC"}
@app.post("/api/v1/identities/{npi}/crosswalks",status_code=201)
def add_crosswalk(npi:str,p:CrosswalkIn,actor:str=Depends(registrar)):
    with connect() as d:
        person=d.execute("SELECT 1 FROM identities WHERE npi=?",(npi,)).fetchone()
        if not person: raise HTTPException(404,detail="Identity not found.")
    if p.system=="HEALTH_EXCHANGE":
        url=os.getenv("NHI_HEALTH_EXCHANGE_LINK_URL","").strip()
        secret=os.getenv("NHI_HEALTH_EXCHANGE_LINK_TOKEN","").strip()
        if not url or not secret: raise HTTPException(503,detail="Health-exchange identity linking is not configured.")
        try:
            response=httpx.post(url,json={"npi":npi,"patient_key":p.external_subject},headers={"X-Identity-Link-Key":secret,"Accept":"application/json"},timeout=httpx.Timeout(8,connect=3),follow_redirects=False,trust_env=False)
            response.raise_for_status()
            result=response.json()
            if not isinstance(result,dict) or result.get("status")!="LINKED": raise ValueError("Invalid link response")
        except (httpx.HTTPError,ValueError) as exc:
            raise HTTPException(502,detail="Health-exchange identity link could not be established.") from exc
    with connect() as d:
        if not d.execute("SELECT 1 FROM identities WHERE npi=?",(npi,)).fetchone(): raise HTTPException(404,detail="Identity not found.")
        try:d.execute("INSERT INTO crosswalks VALUES(?,?,?,?)",(npi,p.system,p.external_subject,iso()))
        except sqlite3.IntegrityError: raise HTTPException(409,detail="External subject is already linked or this NPI already has a link for that system.")
    audit(npi,actor,"IDENTITY_CROSSWALK_CREATED")
    return {"npi":npi,"system":p.system,"external_subject":p.external_subject,"status":"LINKED","notice":"Synthetic crosswalk linked to the health exchange; source clinical records remain with providers."}
@app.get("/api/v1/identities/{npi}/audit")
def identity_audit(npi:str,actor:str=Depends(registrar)):
    with connect() as d: rows=d.execute("SELECT actor,action,outcome,occurred_at FROM audit WHERE npi=? ORDER BY occurred_at DESC LIMIT 100",(npi,)).fetchall()
    return {"npi":npi,"events":[dict(x) for x in rows]}
