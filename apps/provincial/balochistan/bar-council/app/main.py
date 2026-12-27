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
app = FastAPI(title="Balochistan Bar Council Lawyer Registration Sandbox", version="0.1.0", description="Bar enrolment application and verification sandbox; only the Bar Council can grant, suspend or revoke advocate status.")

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
    return """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Bar Council enrolment pilot</title><style>body{font:16px system-ui;max-width:820px;margin:2rem auto;padding:0 1rem}label{display:block;margin:.7rem 0}input,button{font:inherit;padding:.5rem;max-width:100%;box-sizing:border-box}input{width:100%}fieldset{margin:1rem 0;padding:1rem}pre{white-space:pre-wrap;background:#eee;padding:1rem}.warning{background:#fff3d6;padding:1rem}</style></head><body>
<h1>Balochistan Bar Council — enrolment pilot</h1><p class="warning"><b>Demonstration only; not an official Bar Council service or advocate roll.</b> Use synthetic data and document references only. Do not enter CNICs, personal contact details or real credentials. Only the Bar Council can grant or verify enrolment.</p>
<form id="f"><fieldset><legend>Enrolment application</legend><label>Applicant name (demo)<input name="full_name" required></label><label>District<input name="district" required></label><label>Bar association<input name="bar_association" required></label><label>Law degree document reference<input name="law_degree_reference" required placeholder="SYNTH-DEGREE-001"></label><label>Training reference (optional)<input name="training_reference"></label><label>Synthetic applicant reference<input name="applicant_reference" required placeholder="SYNTH-APPLICANT-001"></label><button>Submit pilot application</button></fieldset></form>
<fieldset><legend>Sandbox enrolment verification</legend><label>Enrolment reference<input id="num" placeholder="DEMO-001"></label><button id="verify" type="button">Verify sandbox record</button></fieldset><pre id="out" aria-live="polite">Results appear here.</pre><a href="/docs">API documentation</a> · <a href="/api/v1/directory">Sandbox directory</a>
<script>const out=document.getElementById('out'),show=x=>out.textContent=JSON.stringify(x,null,2);document.getElementById('f').onsubmit=async e=>{e.preventDefault();const f=new FormData(e.target),b=Object.fromEntries(['full_name','district','bar_association','law_degree_reference','training_reference','applicant_reference'].map(k=>[k,f.get(k)||null]));try{const r=await fetch('/api/v1/enrolments',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)});show(await r.json())}catch(_){show({error:'Request failed'})}};document.getElementById('verify').onclick=async()=>{const n=document.getElementById('num').value.trim();if(!n)return show({error:'Enter a demo enrolment reference'});const r=await fetch('/api/v1/verify/'+encodeURIComponent(n));show(await r.json())};</script></body></html>"""

@app.get("/health")
def health(): return {"service": "balochistan-bar-council", "status": "sandbox", "official_integration": False}

class Enrolment(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    district: str = Field(min_length=2, max_length=80)
    bar_association: str = Field(min_length=2, max_length=120)
    law_degree_reference: str = Field(min_length=4, max_length=100, description="Synthetic document reference")
    training_reference: str | None = Field(default=None, max_length=100)
    applicant_reference: str = Field(min_length=4, max_length=80, description="Synthetic identity reference only")

@app.post("/api/v1/enrolments",status_code=201)
def apply(body: Enrolment):
    ref="BBC-"+uuid.uuid4().hex[:12].upper()
    with db() as con:
        con.execute("INSERT INTO applications VALUES(?,?,?,?,?)",(ref,json.dumps(body.model_dump()),"SUBMITTED",now(),now()))
        record_event(con,ref,"applicant","ENROLMENT_SUBMITTED",{})
    return {"reference":ref,"status":"SUBMITTED","notice":"Application receipt only; it is not an advocate licence."}

@app.post("/api/v1/enrolments/{ref}/decision")
def decision(ref: str, decision: str, enrolment_number: str | None = None, x_agency_token: str | None = Header(default=None)):
    agency_auth(x_agency_token)
    if decision not in {"ENROLLED","REJECTED","MORE_INFORMATION"}: raise HTTPException(422,"Unsupported Bar Council decision")
    if decision=="ENROLLED" and (not enrolment_number or len(enrolment_number)>80): raise HTTPException(422,"Official enrolment number is required")
    with db() as con:
        row=get_record(con,ref)
        if row["status"] not in {"SUBMITTED","MORE_INFORMATION"}: raise HTTPException(409,"Application is not reviewable")
        payload=json.loads(row["payload"]); payload["enrolment_number"]=enrolment_number if decision=="ENROLLED" else None
        con.execute("UPDATE applications SET payload=?,status=?,updated_at=? WHERE id=?",(json.dumps(payload),decision,now(),ref))
        record_event(con,ref,"bar_council","ENROLMENT_"+decision,{"enrolment_number":enrolment_number})
    return {"reference":ref,"status":decision}

@app.get("/api/v1/directory")
def directory(district: str | None = None):
    with db() as con:
        rows=con.execute("SELECT * FROM applications WHERE status='ENROLLED' ORDER BY created_at").fetchall()
        result=[]
        for row in rows:
            p=json.loads(row["payload"])
            if district and p["district"].casefold()!=district.casefold(): continue
            result.append({"name":p["full_name"],"district":p["district"],"bar_association":p["bar_association"],"enrolment_number":p["enrolment_number"],"standing":"ENROLLED_IN_SANDBOX"})
        return {"records":result,"notice":"Not an authoritative public roll; verify directly with Balochistan Bar Council."}

@app.get("/api/v1/verify/{enrolment_number}")
def verify(enrolment_number: str):
    with db() as con:
        rows=con.execute("SELECT payload FROM applications WHERE status='ENROLLED'").fetchall()
        for row in rows:
            p=json.loads(row["payload"])
            if p.get("enrolment_number")==enrolment_number:
                return {"found":True,"name":p["full_name"],"district":p["district"],"status":"ENROLLED_IN_SANDBOX","authoritative":False}
    return {"found":False,"authoritative":False}
