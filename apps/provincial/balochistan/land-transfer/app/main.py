"""Independent agency workflow sandbox. Synthetic records only; no official registry write-back."""
import hashlib, hmac, json, os, sqlite3, uuid
from datetime import datetime, timezone
from pathlib import Path
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

APP_DIR = Path(__file__).resolve().parent
DB_PATH = os.getenv("DB_PATH", str(APP_DIR / "sandbox.sqlite3"))
AGENCY_TOKEN = os.getenv("AGENCY_TOKEN", "")
app = FastAPI(title="Balochistan Land Transfer Application Sandbox", version="0.1.0", description="Land transaction intake sandbox; it does not register a deed, attest a mutation or change legal title.")

def now():
    return datetime.now(timezone.utc).isoformat()

def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con

@app.on_event("startup")
def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS applications (
            id TEXT PRIMARY KEY, payload TEXT NOT NULL, status TEXT NOT NULL,
            created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""")
        con.execute("""CREATE TABLE IF NOT EXISTS audit_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT, application_id TEXT NOT NULL,
            actor TEXT NOT NULL, action TEXT NOT NULL, detail TEXT NOT NULL,
            created_at TEXT NOT NULL)""")

def agency_auth(token):
    if not AGENCY_TOKEN:
        raise HTTPException(503, "Agency staff actions are disabled until an agency-managed token is configured")
    if not token or not hmac.compare_digest(token, AGENCY_TOKEN):
        raise HTTPException(401, "Invalid agency credential")

def record_event(con, app_id, actor, action, detail):
    con.execute("INSERT INTO audit_events(application_id,actor,action,detail,created_at) VALUES(?,?,?,?,?)",
                (app_id, actor, action, json.dumps(detail, sort_keys=True), now()))

def get_record(con, app_id):
    row = con.execute("SELECT * FROM applications WHERE id=?", (app_id,)).fetchone()
    if not row: raise HTTPException(404, "Application not found")
    return row

def public_record(row):
    return {"reference": row["id"], "status": row["status"], "created_at": row["created_at"],
            "updated_at": row["updated_at"], "application": json.loads(row["payload"])}

@app.get("/", response_class=HTMLResponse)
def portal():
    return """<!doctype html><html><head><meta charset='utf-8'><title>Balochistan Land Transfer Application Sandbox</title></head>
    <body><h1>Balochistan Land Transfer Application Sandbox</h1><p>Independent proof-of-concept portal. Synthetic data only; not an official agency service.</p>
    <p>Use the API documentation at <a href='/docs'>/docs</a>. Public status lookup is available by reference.</p></body></html>"""

@app.get("/health")
def health(): return {"service": "balochistan-land-transfer", "status": "sandbox", "official_integration": False}

class LandTransfer(BaseModel):
    district: str = Field(min_length=2, max_length=80)
    tehsil: str = Field(min_length=2, max_length=80)
    mouza: str = Field(min_length=2, max_length=100)
    parcel_reference: str = Field(min_length=4, max_length=100, description="Synthetic parcel reference; not a live khasra/khata record")
    deed_reference: str = Field(min_length=4, max_length=100, description="Synthetic deed/document reference")
    seller_reference: str = Field(min_length=4, max_length=80, description="Synthetic party reference")
    buyer_reference: str = Field(min_length=4, max_length=80, description="Synthetic party reference")
    seller_consent_verified: bool = False
    buyer_consent_verified: bool = False

@app.post("/api/v1/transfers",status_code=201)
def create(body: LandTransfer):
    if body.seller_reference==body.buyer_reference: raise HTTPException(422,"Seller and buyer must be distinct parties")
    ref="LAND-"+uuid.uuid4().hex[:12].upper()
    payload=body.model_dump()
    with db() as con:
        con.execute("INSERT INTO applications VALUES(?,?,?,?,?)",(ref,json.dumps(payload),"SUBMITTED",now(),now()))
        record_event(con,ref,"applicant","TRANSFER_REQUEST_SUBMITTED",{})
    return {"reference":ref,"status":"SUBMITTED","notice":"Intake receipt only; title and mutation remain unchanged."}

@app.post("/api/v1/transfers/{ref}/consent-evidence")
def consent(ref: str, party: str, evidence_reference: str, x_agency_token: str | None = Header(default=None)):
    agency_auth(x_agency_token)
    if party not in {"seller","buyer"} or not evidence_reference or len(evidence_reference)>120: raise HTTPException(422,"Invalid consent evidence")
    with db() as con:
        row=get_record(con,ref); p=json.loads(row["payload"])
        # Staff may record a reference, but cannot self-assert verified consent.
        p[party+"_consent_evidence_reference"]=evidence_reference
        con.execute("UPDATE applications SET payload=?,updated_at=? WHERE id=?",(json.dumps(p),now(),ref))
        record_event(con,ref,"revenue_staff","CONSENT_EVIDENCE_REFERENCE_RECORDED",{"party":party})
    return {"reference":ref,"status":row["status"],"notice":"Evidence reference recorded; consent authenticity remains unverified."}

@app.post("/api/v1/transfers/{ref}/decision")
def decision(ref: str, decision: str, note: str = "", x_agency_token: str | None = Header(default=None)):
    agency_auth(x_agency_token)
    if decision not in {"MORE_INFORMATION","REJECTED","APPROVED_FOR_MUTATION"}: raise HTTPException(422,"Unsupported revenue decision")
    with db() as con:
        row=get_record(con,ref); p=json.loads(row["payload"])
        if decision=="APPROVED_FOR_MUTATION":
            raise HTTPException(409,"Mutation approval is disabled until official deed registration, party identity/consent verification and Board of Revenue system integration are authorised")
        if row["status"] not in {"SUBMITTED","MORE_INFORMATION"}: raise HTTPException(409,"Transfer is not reviewable")
        con.execute("UPDATE applications SET status=?,updated_at=? WHERE id=?",(decision,now(),ref))
        record_event(con,ref,"revenue_officer","TRANSFER_"+decision,{"note":note[:500]})
    return {"reference":ref,"status":decision,"notice":"No land record or ownership title has been changed."}

@app.get("/api/v1/transfers/{ref}")
def status(ref: str):
    with db() as con: return public_record(get_record(con,ref))
