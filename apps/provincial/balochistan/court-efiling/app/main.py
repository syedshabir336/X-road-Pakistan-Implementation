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
app = FastAPI(title="Balochistan Court E-Filing Sandbox", version="0.1.0", description="Court filing intake sandbox; filing is not legally lodged until the competent court registry accepts it.")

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
    return """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Court e-filing pilot</title><style>body{font:16px system-ui;max-width:820px;margin:2rem auto;padding:0 1rem}label{display:block;margin:.7rem 0}input,select,textarea,button{font:inherit;padding:.5rem;max-width:100%;box-sizing:border-box}input,select,textarea{width:100%}fieldset{margin:1rem 0;padding:1rem}pre{white-space:pre-wrap;background:#eee;padding:1rem}.warning{background:#fff3d6;padding:1rem}</style></head><body>
<h1>Court e-filing — pilot</h1><p class="warning"><b>Not an official court portal.</b> Synthetic references only. A receipt here is not a court filing, case number, fee receipt or proof of service. Do not enter CNICs or confidential facts.</p>
<form id="f"><fieldset><legend>Filing intake</legend>
<label>Court<input name="court" required placeholder="Demo District Court"></label><label>District<input name="district" required placeholder="Quetta"></label>
<label>Case category<select name="case_category"><option>Civil</option><option>Criminal</option><option>Family</option><option>Constitutional</option><option>Other</option></select></label>
<label>Filing type<input name="filing_type" required placeholder="Suit / appeal / petition"></label><label>Synthetic party reference<input name="party_reference" required minlength="4" placeholder="SYNTH-PARTY-001"></label>
<label>Advocate enrolment reference (optional)<input name="advocate_enrolment_ref"></label><label>Document labels / synthetic refs (one per line)<textarea name="document_manifest"></textarea></label>
<label><input type="checkbox" name="declaration" required style="width:auto"> I confirm this is synthetic demo data and understand this is not a legal filing.</label><button>Create pilot draft</button></fieldset></form>
<fieldset><legend>Check reference</legend><label>Reference<input id="ref" placeholder="CF-..."></label><button id="check" type="button">Check status</button></fieldset><pre id="out" aria-live="polite">Results appear here.</pre><a href="/docs">API documentation</a>
<script>const out=document.getElementById('out'),show=x=>out.textContent=JSON.stringify(x,null,2);
document.getElementById('f').onsubmit=async e=>{e.preventDefault();const f=new FormData(e.target),b={court:f.get('court'),district:f.get('district'),case_category:f.get('case_category'),filing_type:f.get('filing_type'),party_reference:f.get('party_reference'),advocate_enrolment_ref:f.get('advocate_enrolment_ref')||null,document_manifest:f.get('document_manifest').split('\n').map(x=>x.trim()).filter(Boolean),declaration:f.has('declaration')};try{const r=await fetch('/api/v1/filings',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)}),j=await r.json();show(j);if(r.ok)document.getElementById('ref').value=j.reference}catch(_){show({error:'Request failed'})}};
document.getElementById('check').onclick=async()=>{const x=document.getElementById('ref').value.trim();if(!x)return show({error:'Enter a reference'});const r=await fetch('/api/v1/filings/'+encodeURIComponent(x));show(await r.json())};</script></body></html>"""

@app.get("/health")
def health(): return {"service": "balochistan-court-efiling", "status": "sandbox", "official_integration": False}

class Filing(BaseModel):
    court: str = Field(min_length=2, max_length=120)
    case_category: str = Field(min_length=2, max_length=80)
    filing_type: str = Field(min_length=2, max_length=80)
    district: str = Field(min_length=2, max_length=80)
    party_reference: str = Field(min_length=4, max_length=80, description="Synthetic reference; never submit a real CNIC")
    advocate_enrolment_ref: str | None = Field(default=None, max_length=80)
    document_manifest: list[str] = Field(default_factory=list, max_length=30, description="Document labels/references only; no file upload")
    declaration: bool = False

@app.post("/api/v1/filings", status_code=201)
def create_filing(body: Filing):
    if not body.declaration: raise HTTPException(422, "Applicant declaration is required")
    ref = "CF-" + uuid.uuid4().hex[:12].upper()
    payload = body.model_dump()
    with db() as con:
        con.execute("INSERT INTO applications VALUES(?,?,?,?,?)",(ref,json.dumps(payload), "DRAFT",now(),now()))
        record_event(con,ref,"applicant","DRAFT_CREATED",{"court":body.court})
    return {"reference":ref,"status":"DRAFT","notice":"Sandbox receipt only; not a court filing number."}

@app.post("/api/v1/filings/{ref}/submit")
def submit(ref: str):
    with db() as con:
        row=get_record(con,ref)
        if row["status"]!="DRAFT": raise HTTPException(409,"Only drafts may be submitted")
        con.execute("UPDATE applications SET status='SUBMITTED',updated_at=? WHERE id=?",(now(),ref))
        record_event(con,ref,"applicant","SUBMITTED",{})
        return {"reference":ref,"status":"SUBMITTED","notice":"Awaiting authorised registry scrutiny; no case institution is implied."}

@app.post("/api/v1/registry/{ref}/decision")
def registry_decision(ref: str, decision: str, note: str = "", x_agency_token: str | None = Header(default=None)):
    agency_auth(x_agency_token)
    if decision not in {"ACCEPTED_FOR_REGISTRY","DEFICIENT"}: raise HTTPException(422,"Unsupported registry decision")
    with db() as con:
        row=get_record(con,ref)
        if row["status"]!="SUBMITTED": raise HTTPException(409,"Filing is not awaiting registry scrutiny")
        con.execute("UPDATE applications SET status=?,updated_at=? WHERE id=?",(decision,now(),ref))
        record_event(con,ref,"court_registry","REGISTRY_"+decision,{"note":note[:500]})
    return {"reference":ref,"status":decision,"notice":"Demo registry decision only; connect to the authorised court CMS before legal use."}

@app.get("/api/v1/filings/{ref}")
def filing_status(ref: str):
    with db() as con: return public_record(get_record(con,ref))

@app.get("/api/v1/filings/{ref}/events")
def filing_events(ref: str):
    with db() as con:
        get_record(con,ref)
        rows=con.execute("SELECT actor,action,detail,created_at FROM audit_events WHERE application_id=? ORDER BY id",(ref,)).fetchall()
        return {"reference":ref,"events":[{**dict(r),"detail":json.loads(r["detail"])} for r in rows]}
