"""Synthetic-only federated health exchange API. Not for real clinical use."""
import base64, urllib.parse, urllib.request
import json, os, sqlite3, uuid, jwt
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from fastapi import FastAPI, Depends, Header, HTTPException
from pydantic import BaseModel, Field

EXCHANGE_DB=os.getenv("HEALTH_EXCHANGE_DATABASE","/data/exchange.db")
PROVIDER_DB=os.getenv("HEALTH_PROVIDER_DATABASE","/provider-data/provider.db")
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
RESOURCE_TYPES={"Encounter","Condition","AllergyIntolerance","Observation","DiagnosticReport","DocumentReference","MedicationRequest","MedicationStatement","MedicationDispense","ServiceRequest"}
CATEGORIES={"Encounter":"encounters","Condition":"conditions","AllergyIntolerance":"allergies","Observation":"observations","DiagnosticReport":"reports","DocumentReference":"documents","MedicationRequest":"medications","MedicationStatement":"medications","MedicationDispense":"medications","ServiceRequest":"orders"}
def now(): return datetime.now(timezone.utc)
def iso(): return now().isoformat()
def dbopen(path):
    Path(path).parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(path,timeout=10); db.row_factory=sqlite3.Row; db.execute("PRAGMA foreign_keys=ON"); return db
def initialize():
    with dbopen(EXCHANGE_DB) as d:
        d.executescript("""
        CREATE TABLE IF NOT EXISTS locators(locator_id TEXT PRIMARY KEY,patient_key TEXT NOT NULL,provider_id TEXT NOT NULL,resource_id TEXT NOT NULL,resource_type TEXT NOT NULL,category TEXT NOT NULL,created_at TEXT NOT NULL,UNIQUE(provider_id,resource_id));
        CREATE INDEX IF NOT EXISTS ix_locators_patient ON locators(patient_key);
        CREATE TABLE IF NOT EXISTS consents(consent_id TEXT PRIMARY KEY,patient_key TEXT NOT NULL,organization_id TEXT NOT NULL,resource_types TEXT NOT NULL,expires_at TEXT NOT NULL,revoked_at TEXT,created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS audit(event_id TEXT PRIMARY KEY,patient_key TEXT NOT NULL,actor_id TEXT NOT NULL,organization_id TEXT,action TEXT NOT NULL,outcome TEXT NOT NULL,purpose TEXT NOT NULL,occurred_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS prescriptions(prescription_id TEXT PRIMARY KEY,patient_key TEXT NOT NULL,provider_id TEXT NOT NULL,prescriber_id TEXT NOT NULL,medication_label TEXT NOT NULL,dosage_text TEXT NOT NULL,valid_until TEXT NOT NULL,status TEXT NOT NULL,created_at TEXT NOT NULL,dispensed_at TEXT,pharmacy_id TEXT,idempotency_key TEXT UNIQUE);
        CREATE TABLE IF NOT EXISTS identity_links(npi TEXT PRIMARY KEY,patient_key TEXT NOT NULL UNIQUE,linked_at TEXT NOT NULL);
        """)
    with dbopen(PROVIDER_DB) as d:
        d.executescript("""CREATE TABLE IF NOT EXISTS clinical_resources(provider_id TEXT NOT NULL,resource_id TEXT NOT NULL,patient_key TEXT NOT NULL,resource_type TEXT NOT NULL,payload TEXT NOT NULL,created_at TEXT NOT NULL,PRIMARY KEY(provider_id,resource_id)); CREATE INDEX IF NOT EXISTS ix_provider_patient ON clinical_resources(provider_id,patient_key);""")
def mapping(name):
    try:
        value=json.loads(os.getenv(name) or "{}")
        if not isinstance(value,dict): raise ValueError
        return value
    except ValueError: raise HTTPException(503,detail=f"{name} must be a JSON object.")
def token(auth):
    if not auth or not auth.startswith("Bearer "): raise HTTPException(401,detail="Bearer authentication required.")
    return auth[7:]
def verified_claims(auth):
    raw=token(auth)
    try:
        key=OIDC_JWKS.get_signing_key_from_jwt(raw).key
        claims=jwt.decode(raw,key,algorithms=["RS256"],issuer=OIDC_ISSUER,audience=OIDC_AUDIENCE,options={"require":["exp","iat","sub","iss","aud"]})
        if not oidc_session_is_active(raw): raise ValueError("Inactive OIDC session")
        return claims
    except Exception as exc:
        raise HTTPException(401,detail="OIDC access token validation failed.") from exc
def canonical_patient_key(value):
    if isinstance(value,str) and value.startswith("npi-demo-"):
        with dbopen(EXCHANGE_DB) as d:
            row=d.execute("SELECT patient_key FROM identity_links WHERE npi=?",(value,)).fetchone()
        if not row: raise HTTPException(404,detail="NPI is not linked to a health-exchange patient.")
        return row["patient_key"]
    if not isinstance(value,str) or not value.startswith("demo-"): raise HTTPException(422,detail="Unsupported synthetic patient identifier.")
    return value
def patient(authorization:str|None=Header(default=None)):
    if OIDC_REQUIRED:
        claims=verified_claims(authorization)
        key=claims.get("npi")
        roles=claims.get("roles")
        if not isinstance(roles,list) or not all(isinstance(role,str) for role in roles) or "PATIENT" not in roles or not isinstance(key,str) or not key.startswith("npi-demo-"):
            raise HTTPException(403,detail="Patient role and NPI claim required.")
        return canonical_patient_key(key)
    key=mapping("HEALTH_PATIENT_TOKENS").get(token(authorization))
    if not isinstance(key,str) or not (key.startswith("demo-") or key.startswith("npi-demo-")): raise HTTPException(401,detail="Patient authentication failed.")
    return canonical_patient_key(key)
def clinician(authorization:str|None=Header(default=None)):
    if OIDC_REQUIRED:
        claims=verified_claims(authorization)
        actor={"actor_id":claims.get("actor_id") or claims["sub"],"organization_id":claims.get("organization_id"),"roles":claims.get("roles",[])}
    else:
        actor=mapping("HEALTH_CLINICIAN_TOKENS").get(token(authorization))
    roles=actor.get("roles") if isinstance(actor,dict) else None
    if not isinstance(actor,dict) or not isinstance(roles,list) or not all(isinstance(role,str) for role in roles) or "CLINICIAN" not in roles or not actor.get("actor_id") or not actor.get("organization_id"): raise HTTPException(401,detail="Clinician authentication failed.")
    return actor
def pharmacy(authorization:str|None=Header(default=None)):
    if OIDC_REQUIRED:
        claims=verified_claims(authorization)
        roles=claims.get("roles")
        if not isinstance(roles,list) or not all(isinstance(role,str) for role in roles) or "PHARMACY" not in roles: raise HTTPException(403,detail="Pharmacy role required.")
        value=claims.get("pharmacy_id") or claims.get("organization_id")
    else:
        value=mapping("HEALTH_PHARMACY_TOKENS").get(token(authorization))
    if not isinstance(value,str) or not value: raise HTTPException(401,detail="Pharmacy authentication failed.")
    return value
def provider(x_provider_key:str|None=Header(default=None),authorization:str|None=Header(default=None)):
    if OIDC_REQUIRED:
        claims=verified_claims(authorization)
        roles=claims.get("roles")
        scope=claims.get("scope","")
        if not isinstance(roles,list) or not all(isinstance(role,str) for role in roles) or "PROVIDER" not in roles or not isinstance(scope,str) or "xroad.service" not in scope.split():
            raise HTTPException(status_code=403,detail="Provider service identity and scope required.")
        value=claims.get("provider_id")
    else:
        value=mapping("HEALTH_PROVIDER_API_KEYS").get(x_provider_key or "")
    if not isinstance(value,str) or not value: raise HTTPException(401,detail="Provider authentication failed.")
    return value
def audit(key,actor,org,action,outcome,purpose):
    with dbopen(EXCHANGE_DB) as d: d.execute("INSERT INTO audit VALUES(?,?,?,?,?,?,?,?)",(str(uuid.uuid4()),key,actor,org,action,outcome,purpose,iso()))
@asynccontextmanager
async def lifespan(_): initialize(); yield
app=FastAPI(title="Pakistan Federated Health Exchange (Synthetic)",version="0.1.0",description="Synthetic-only federated health-record and e-prescription sandbox.",lifespan=lifespan)
class RecordIn(BaseModel): resource:dict
class ConsentIn(BaseModel):
    organization_id:str=Field(min_length=3,max_length=120)
    resource_types:list[str]=Field(min_length=1,max_length=20)
    expires_at:datetime
class RxIn(BaseModel):
    patient_key:str=Field(pattern=r"^demo-[a-zA-Z0-9-]{3,80}$")
    medication_label:str=Field(min_length=3,max_length=160)
    dosage_text:str=Field(min_length=3,max_length=300)
    valid_until:datetime
class DispenseIn(BaseModel): idempotency_key:str=Field(min_length=12,max_length=128)
@app.get("/health")
def health(): return {"status":"ok","data_classification":"SYNTHETIC"}
@app.get("/health/ready")
def ready():
    try:
        with dbopen(EXCHANGE_DB) as d:d.execute("SELECT 1")
        with dbopen(PROVIDER_DB) as d:d.execute("SELECT 1")
    except sqlite3.Error: raise HTTPException(503,detail="Database unavailable.")
    return {"status":"ready","data_classification":"SYNTHETIC"}
class IdentityLinkIn(BaseModel):
    npi:str=Field(pattern=r"^npi-demo-[a-f0-9]{32}$")
    patient_key:str=Field(pattern=r"^demo-[A-Za-z0-9-]{3,80}$")
@app.post("/api/v1/identity-links",status_code=201)
def create_identity_link(p:IdentityLinkIn,x_identity_link_key:str|None=Header(default=None)):
    import hmac
    expected=os.getenv("HEALTH_IDENTITY_LINK_TOKEN","")
    if not expected or not x_identity_link_key or not hmac.compare_digest(expected,x_identity_link_key):
        raise HTTPException(401,detail="Authorized identity-link service required.")
    with dbopen(EXCHANGE_DB) as d:
        existing=d.execute("SELECT npi,patient_key FROM identity_links WHERE npi=? OR patient_key=?",(p.npi,p.patient_key)).fetchone()
        if existing:
            if existing["npi"]==p.npi and existing["patient_key"]==p.patient_key:
                return {"status":"LINKED","npi":p.npi,"data_classification":"SYNTHETIC"}
            raise HTTPException(409,detail="NPI or health-exchange patient key is already linked.")
        d.execute("INSERT INTO identity_links VALUES(?,?,?)",(p.npi,p.patient_key,iso()))
    return {"status":"LINKED","npi":p.npi,"data_classification":"SYNTHETIC"}
@app.post("/api/v1/providers/{provider_id}/patients/{patient_key}/records",status_code=201)
def submit_record(provider_id:str,patient_key:str,payload:RecordIn,actor:str=Depends(provider)):
    if actor!=provider_id: raise HTTPException(403,detail="Provider identity mismatch.")
    if not patient_key.startswith("demo-"): raise HTTPException(422,detail="Only synthetic patient keys accepted.")
    resource=payload.resource; kind=resource.get("resourceType"); rid=resource.get("id")
    if kind not in RESOURCE_TYPES or not isinstance(rid,str) or not rid: raise HTTPException(422,detail="Supported FHIR resourceType and id required.")
    subject=resource.get("subject") or resource.get("patient") or {}
    subject_ref=subject.get("reference") if isinstance(subject,dict) else None
    subject_key=subject.get("identifier",{}).get("value") if isinstance(subject,dict) and isinstance(subject.get("identifier"),dict) else None
    if subject_ref != f"Patient/{patient_key}" and subject_key != patient_key:
        raise HTTPException(422,detail="FHIR subject must match the synthetic patient key in the request path.")
    created=iso()
    try:
        with dbopen(PROVIDER_DB) as d:d.execute("INSERT INTO clinical_resources VALUES(?,?,?,?,?,?)",(provider_id,rid,patient_key,kind,json.dumps(resource,separators=(",",":")),created))
    except sqlite3.IntegrityError: raise HTTPException(409,detail="Provider resource id already exists.")
    with dbopen(EXCHANGE_DB) as d:d.execute("INSERT INTO locators VALUES(?,?,?,?,?,?,?)",(str(uuid.uuid4()),patient_key,provider_id,rid,kind,CATEGORIES[kind],created))
    return {"status":"accepted","provider_id":provider_id,"resource_id":rid,"resource_type":kind,"data_classification":"SYNTHETIC"}
@app.post("/api/v1/patients/{patient_key}/consents",status_code=201)
def grant(patient_key:str,p:ConsentIn,owner:str=Depends(patient)):
    patient_key=canonical_patient_key(patient_key)
    if owner!=patient_key: raise HTTPException(403,detail="Cannot grant consent for another patient.")
    if any(x not in RESOURCE_TYPES for x in p.resource_types): raise HTTPException(422,detail="Unsupported resource type.")
    if p.expires_at.tzinfo is None or p.expires_at<=now(): raise HTTPException(422,detail="Consent expiry must be future-dated and timezone-aware.")
    cid=str(uuid.uuid4())
    with dbopen(EXCHANGE_DB) as d:d.execute("INSERT INTO consents VALUES(?,?,?,?,?,NULL,?)",(cid,patient_key,p.organization_id,json.dumps(sorted(set(p.resource_types))),p.expires_at.isoformat(),iso()))
    audit(patient_key,"patient:"+patient_key,None,"CONSENT_GRANTED","SUCCESS","PATIENT_CONTROL")
    return {"consent_id":cid,"status":"ACTIVE","expires_at":p.expires_at.isoformat()}
@app.get("/api/v1/patients/{patient_key}/consents")
def list_consents(patient_key:str,owner:str=Depends(patient)):
    patient_key=canonical_patient_key(patient_key)
    if owner!=patient_key: raise HTTPException(403,detail="Cannot view another patient's consents.")
    with dbopen(EXCHANGE_DB) as d:
        rows=d.execute("SELECT consent_id,organization_id,resource_types,expires_at,revoked_at,created_at FROM consents WHERE patient_key=? ORDER BY created_at DESC",(patient_key,)).fetchall()
    entries=[]
    for row in rows:
        expiry=datetime.fromisoformat(row["expires_at"])
        status="REVOKED" if row["revoked_at"] else ("ACTIVE" if expiry.tzinfo and expiry>now() else "EXPIRED")
        entries.append({"consent_id":row["consent_id"],"organization_id":row["organization_id"],"resource_types":json.loads(row["resource_types"]),"expires_at":row["expires_at"],"revoked_at":row["revoked_at"],"created_at":row["created_at"],"status":status})
    audit(patient_key,"patient:"+patient_key,None,"CONSENTS_LISTED","SUCCESS","PATIENT_CONTROL")
    return {"patient_key":patient_key,"consents":entries,"consent_count":len(entries),"data_classification":"SYNTHETIC"}
@app.post("/api/v1/patients/{patient_key}/consents/{consent_id}/revoke")
def revoke(patient_key:str,consent_id:str,owner:str=Depends(patient)):
    patient_key=canonical_patient_key(patient_key)
    if owner!=patient_key: raise HTTPException(403,detail="Cannot revoke another patient's consent.")
    with dbopen(EXCHANGE_DB) as d:
        cur=d.execute("UPDATE consents SET revoked_at=? WHERE consent_id=? AND patient_key=? AND revoked_at IS NULL",(iso(),consent_id,patient_key))
        if cur.rowcount!=1: raise HTTPException(404,detail="Active consent not found.")
    audit(patient_key,"patient:"+patient_key,None,"CONSENT_REVOKED","SUCCESS","PATIENT_CONTROL")
    return {"consent_id":consent_id,"status":"REVOKED"}
def get_records(key,types=None):
    sql="SELECT * FROM locators WHERE patient_key=?"; args=[key]
    if types: sql+=" AND resource_type IN ("+",".join("?" for _ in types)+")"; args.extend(types)
    sql+=" ORDER BY created_at ASC, provider_id ASC, resource_id ASC"
    with dbopen(EXCHANGE_DB) as d: locs=d.execute(sql,args).fetchall()
    out=[]
    for loc in locs:
        with dbopen(PROVIDER_DB) as d:r=d.execute("SELECT payload FROM clinical_resources WHERE provider_id=? AND resource_id=? AND patient_key=?",(loc["provider_id"],loc["resource_id"],key)).fetchone()
        if r: out.append({"provider_id":loc["provider_id"],"resource_type":loc["resource_type"],"resource_id":loc["resource_id"],"category":loc["category"],"recorded_at":loc["created_at"],"resource":json.loads(r["payload"]),"data_classification":"SYNTHETIC"})
    return out
@app.get("/api/v1/patients/{patient_key}/records")
def own_records(patient_key:str,owner:str=Depends(patient)):
    patient_key=canonical_patient_key(patient_key)
    if owner!=patient_key: raise HTTPException(403,detail="Cannot view another patient's records.")
    records=get_records(patient_key); audit(patient_key,"patient:"+patient_key,None,"RECORDS_READ","SUCCESS","PATIENT_ACCESS")
    return {"patient_key":patient_key,"records":records,"record_count":len(records),"source_providers":sorted({r["provider_id"] for r in records}),"coverage_note":"Only records from connected providers are shown.","data_classification":"SYNTHETIC"}
@app.get("/api/v1/clinicians/patients/{patient_key}/records")
def clinician_records(patient_key:str,actor:dict=Depends(clinician)):
    patient_key=canonical_patient_key(patient_key)
    with dbopen(EXCHANGE_DB) as d: grants=d.execute("SELECT resource_types,expires_at FROM consents WHERE patient_key=? AND organization_id=? AND revoked_at IS NULL",(patient_key,actor["organization_id"])).fetchall()
    allowed=set()
    for g in grants:
        expiry=datetime.fromisoformat(g["expires_at"])
        if expiry.tzinfo and expiry>now(): allowed.update(json.loads(g["resource_types"]))
    if not allowed:
        audit(patient_key,actor["actor_id"],actor["organization_id"],"RECORDS_READ","DENIED","TREATMENT")
        raise HTTPException(403,detail="No active patient consent for this organization.")
    records=get_records(patient_key,sorted(allowed)); audit(patient_key,actor["actor_id"],actor["organization_id"],"RECORDS_READ","SUCCESS","TREATMENT")
    return {"patient_key":patient_key,"records":records,"record_count":len(records),"source_providers":sorted({r["provider_id"] for r in records}),"data_classification":"SYNTHETIC"}
@app.post("/api/v1/providers/{provider_id}/prescriptions",status_code=201)
def create_rx(provider_id:str,p:RxIn,actor:dict=Depends(clinician)):
    if actor["organization_id"]!=provider_id: raise HTTPException(403,detail="Prescriber organization mismatch.")
    if p.valid_until.tzinfo is None or p.valid_until<=now(): raise HTTPException(422,detail="Expiry must be future-dated and timezone-aware.")
    rid="RX-DEMO-"+uuid.uuid4().hex[:16].upper()
    with dbopen(EXCHANGE_DB) as d:d.execute("INSERT INTO prescriptions VALUES(?,?,?,?,?,?,?,'ACTIVE_DEMO',?,NULL,NULL,NULL)",(rid,p.patient_key,provider_id,actor["actor_id"],p.medication_label,p.dosage_text,p.valid_until.isoformat(),iso()))
    audit(p.patient_key,actor["actor_id"],provider_id,"PRESCRIPTION_CREATED","SUCCESS","PRESCRIBING_DEMO")
    return {"prescription_id":rid,"status":"ACTIVE_DEMO","signature_status":"UNSIGNED_DEMO","notice":"Synthetic only; not a valid prescription or treatment instruction."}
@app.get("/api/v1/pharmacies/prescriptions/{prescription_id}/verify")
def verify_rx(prescription_id:str,pharmacy_id:str=Depends(pharmacy)):
    with dbopen(EXCHANGE_DB) as d:r=d.execute("SELECT * FROM prescriptions WHERE prescription_id=?",(prescription_id,)).fetchone()
    if not r: raise HTTPException(404,detail="Prescription not found.")
    valid=r["status"]=="ACTIVE_DEMO" and datetime.fromisoformat(r["valid_until"])>now()
    audit(r["patient_key"],"pharmacy:"+pharmacy_id,pharmacy_id,"PRESCRIPTION_VERIFY","SUCCESS" if valid else "DENIED","DISPENSING")
    return {"prescription_id":prescription_id,"valid":valid,"status":r["status"],"medication_label":r["medication_label"] if valid else None,"notice":"No real prescriber credential or cryptographic signature is validated."}
@app.post("/api/v1/pharmacies/prescriptions/{prescription_id}/dispense")
def dispense_rx(prescription_id:str,p:DispenseIn,pharmacy_id:str=Depends(pharmacy)):
    with dbopen(EXCHANGE_DB) as d:
        r=d.execute("SELECT * FROM prescriptions WHERE prescription_id=?",(prescription_id,)).fetchone()
        if not r: raise HTTPException(404,detail="Prescription not found.")
        if r["status"]!="ACTIVE_DEMO" or datetime.fromisoformat(r["valid_until"])<=now(): raise HTTPException(409,detail="Prescription expired or already dispensed.")
        try: cur=d.execute("UPDATE prescriptions SET status='DISPENSED_DEMO',dispensed_at=?,pharmacy_id=?,idempotency_key=? WHERE prescription_id=? AND status='ACTIVE_DEMO'",(iso(),pharmacy_id,p.idempotency_key,prescription_id))
        except sqlite3.IntegrityError: raise HTTPException(409,detail="Idempotency key already used.")
        if cur.rowcount!=1: raise HTTPException(409,detail="Prescription already dispensed.")
    audit(r["patient_key"],"pharmacy:"+pharmacy_id,pharmacy_id,"PRESCRIPTION_DISPENSED","SUCCESS","DISPENSING")
    return {"prescription_id":prescription_id,"status":"DISPENSED_DEMO","pharmacy_id":pharmacy_id}
@app.get("/api/v1/patients/{patient_key}/access-history")
def access_history(patient_key:str,owner:str=Depends(patient)):
    patient_key=canonical_patient_key(patient_key)
    if owner!=patient_key: raise HTTPException(403,detail="Cannot view another patient's history.")
    with dbopen(EXCHANGE_DB) as d: rows=d.execute("SELECT actor_id,organization_id,action,outcome,purpose,occurred_at FROM audit WHERE patient_key=? ORDER BY occurred_at DESC LIMIT 200",(patient_key,)).fetchall()
    return {"patient_key":patient_key,"events":[dict(r) for r in rows],"data_classification":"SYNTHETIC"}
