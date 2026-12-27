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
app = FastAPI(title="Balochistan Vehicle Ownership Transfer Sandbox", version="0.1.0", description="Vehicle transfer intake sandbox; it cannot change the official Excise registration record or substitute for required biometric verification.")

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
    return {"reference": row["id"], "status": row["status"], "created_at": row["created_at"], "updated_at": row["updated_at"]}

@app.get("/", response_class=HTMLResponse)
def portal():
    return """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Vehicle transfer pilot</title><style>body{font:16px system-ui;max-width:820px;margin:2rem auto;padding:0 1rem}label{display:block;margin:.7rem 0}input,button{font:inherit;padding:.5rem;max-width:100%;box-sizing:border-box}input{width:100%}fieldset{margin:1rem 0;padding:1rem}pre{white-space:pre-wrap;background:#eee;padding:1rem}.warning{background:#fff3d6;padding:1rem}</style></head><body>
<h1>Vehicle ownership transfer — pilot portal</h1><p class="warning"><b>Not an Excise registration portal.</b> Use synthetic registration, chassis and party references only. Do not enter real registration numbers, VINs, CNICs or biometric data. Seller and buyer biometrics must be verified through an authorised provider; this portal cannot perform verification.</p>
<form id="f"><fieldset><legend>Transfer application</legend><label>Synthetic registration reference<input name="registration_reference" required placeholder="SYNTH-REG-001"></label><label>Synthetic chassis reference<input name="chassis_reference" required placeholder="SYNTH-CHASSIS-001"></label><label>Seller reference<input name="seller_reference" required placeholder="SYNTH-SELLER-001"></label><label>Buyer reference<input name="buyer_reference" required placeholder="SYNTH-BUYER-001"></label><button>Create pilot request</button></fieldset></form>
<fieldset><legend>Check reference</legend><label>Reference<input id="ref" placeholder="VEH-..."></label><button id="check" type="button">Check status</button></fieldset><pre id="out" aria-live="polite">Results appear here.</pre><a href="/docs">API documentation</a>
<script>const out=document.getElementById('out'),show=x=>out.textContent=JSON.stringify(x,null,2);document.getElementById('f').onsubmit=async e=>{e.preventDefault();const f=new FormData(e.target),b=Object.fromEntries(['registration_reference','chassis_reference','seller_reference','buyer_reference'].map(k=>[k,f.get(k)]));try{const r=await fetch('/api/v1/transfers',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)}),j=await r.json();show(j);if(r.ok)document.getElementById('ref').value=j.reference}catch(_){show({error:'Request failed'})}};document.getElementById('check').onclick=async()=>{const x=document.getElementById('ref').value.trim();if(!x)return show({error:'Enter a reference'});const r=await fetch('/api/v1/transfers/'+encodeURIComponent(x));show(await r.json())};</script></body></html>"""

@app.get("/health")
def health(): return {"service": "balochistan-vehicle-transfer", "status": "sandbox", "official_integration": False}

class VehicleTransfer(BaseModel):
    registration_reference: str = Field(min_length=4, max_length=80, description="Synthetic registration reference")
    chassis_reference: str = Field(min_length=4, max_length=100, description="Synthetic chassis reference; do not enter real VIN")
    seller_reference: str = Field(min_length=4, max_length=80, description="Synthetic party reference")
    buyer_reference: str = Field(min_length=4, max_length=80, description="Synthetic party reference")
    seller_biometric_verified: bool = False
    buyer_biometric_verified: bool = False

@app.post("/api/v1/transfers",status_code=201)
def create(body: VehicleTransfer):
    if body.seller_reference==body.buyer_reference: raise HTTPException(422,"Seller and buyer must be distinct parties")
    if body.seller_biometric_verified or body.buyer_biometric_verified: raise HTTPException(422,"Biometric status cannot be self-declared by an applicant")
    ref="VEH-"+uuid.uuid4().hex[:12].upper()
    with db() as con:
        con.execute("INSERT INTO applications VALUES(?,?,?,?,?)",(ref,json.dumps(body.model_dump()),"BIOMETRIC_VERIFICATION_PENDING",now(),now()))
        record_event(con,ref,"applicant","TRANSFER_REQUEST_SUBMITTED",{})
    return {"reference":ref,"status":"BIOMETRIC_VERIFICATION_PENDING","notice":"Application receipt only; Excise ownership record is unchanged."}

@app.post("/api/v1/transfers/{ref}/review")
def review(ref: str, decision: str, note: str = "", x_agency_token: str | None = Header(default=None)):
    agency_auth(x_agency_token)
    if decision not in {"MORE_INFORMATION","REJECTED","APPROVED"}: raise HTTPException(422,"Unsupported Excise decision")
    with db() as con:
        row=get_record(con,ref); p=json.loads(row["payload"])
        if decision=="APPROVED":
            if not (p["seller_biometric_verified"] and p["buyer_biometric_verified"]):
                raise HTTPException(409,"Approval blocked: authenticated seller and purchaser biometric events are required")
            raise HTTPException(409,"Official transfer is disabled until an authorised Excise integration and transaction-signing protocol are configured")
        if row["status"] not in {"BIOMETRIC_VERIFICATION_PENDING","MORE_INFORMATION"}: raise HTTPException(409,"Transfer is not reviewable")
        con.execute("UPDATE applications SET status=?,updated_at=? WHERE id=?",(decision,now(),ref))
        record_event(con,ref,"excise_officer","TRANSFER_"+decision,{"note":note[:500]})
    return {"reference":ref,"status":decision,"notice":"No official registration record has been changed."}

@app.get("/api/v1/transfers/{ref}")
def status(ref: str):
    with db() as con: return public_record(get_record(con,ref))
