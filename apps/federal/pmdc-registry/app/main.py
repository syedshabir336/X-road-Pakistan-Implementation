"""Pakistan Medical & Dental Council National Register national professional registration service.

Development implementation. The statutory council remains the sole authority for
qualification recognition, licensing decisions, register publication and discipline.
"""
import os, sqlite3, uuid, hmac
from datetime import datetime, timezone
from pathlib import Path
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT=Path(__file__).resolve().parent
DB_PATH=os.getenv("DB_PATH",str(ROOT/"pmdc.sqlite3"))
STAFF_TOKEN=os.getenv("STAFF_TOKEN","")
app=FastAPI(title="Pakistan Medical & Dental Council National Register",version="0.1.0",description="Council-owned national registration workflow and public register verification.")
app.mount("/assets",StaticFiles(directory=ROOT/"portal"),name="assets")
def now(): return datetime.now(timezone.utc).isoformat()
def is_expired(valid_until):
 if not valid_until: return False
 try:
  expiry=datetime.fromisoformat(valid_until.replace("Z","+00:00"))
 except ValueError:
  return False
 return expiry.date()<datetime.now(timezone.utc).date()
def db():
 c=sqlite3.connect(DB_PATH,timeout=20); c.row_factory=sqlite3.Row; c.execute("PRAGMA foreign_keys=ON"); return c
@app.on_event("startup")
def init_db():
 with db() as c:
  c.execute("""CREATE TABLE IF NOT EXISTS applications(id TEXT PRIMARY KEY, full_name TEXT NOT NULL,email TEXT NOT NULL,qualification TEXT NOT NULL,institution TEXT NOT NULL,graduation_year INTEGER NOT NULL,category TEXT NOT NULL,details TEXT NOT NULL, evidence_refs TEXT NOT NULL,status TEXT NOT NULL,decision_note TEXT NOT NULL DEFAULT '', registration_no TEXT UNIQUE, submitted_at TEXT NOT NULL, updated_at TEXT NOT NULL)""")
  c.execute("""CREATE TABLE IF NOT EXISTS register(registration_no TEXT PRIMARY KEY,application_id TEXT NOT NULL UNIQUE,full_name TEXT NOT NULL,qualification TEXT NOT NULL,institution TEXT NOT NULL,category TEXT NOT NULL,status TEXT NOT NULL,issued_at TEXT NOT NULL,valid_until TEXT,FOREIGN KEY(application_id) REFERENCES applications(id))""")
  c.execute("""CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT,actor TEXT NOT NULL,action TEXT NOT NULL,application_id TEXT NOT NULL,detail TEXT NOT NULL,created_at TEXT NOT NULL)""")
def staff_auth(token):
 if not STAFF_TOKEN: raise HTTPException(503,"Council staff actions are disabled until STAFF_TOKEN is configured.")
 if not token or not hmac.compare_digest(token,STAFF_TOKEN): raise HTTPException(401,"Council staff credential invalid.")
class ApplicationIn(BaseModel):
 full_name:str=Field(min_length=3,max_length=160)
 email:str=Field(min_length=5,max_length=254)
 qualification:str=Field(min_length=2,max_length=180)
 institution:str=Field(min_length=2,max_length=180)
 graduation_year:int=Field(ge=1950,le=2100)
 category:str=Field(pattern="^(MEDICAL|DENTAL)$")
 registration_pathway:str=Field(pattern="^(PROVISIONAL_LOCAL|PROVISIONAL_FOREIGN|FULL_LOCAL|FULL_FOREIGN|TEMPORARY|RENEWAL)$")
 practitioner_type:str=Field(pattern="^(MEDICAL|DENTAL)$")
 nre_neb_status:str=Field(default="NOT_APPLICABLE",pattern="^(NOT_APPLICABLE|PENDING|PASSED|EXEMPTED)$")
 house_job_completed:bool=False
 evidence_refs:list[str]=Field(default_factory=list,max_length=20)
class ReviewNoteIn(BaseModel):
 outcome:str=Field(pattern="^(EVIDENCE_VERIFIED|EVIDENCE_GAP|IDENTITY_CHECK_REQUIRED|QUALIFICATION_CHECK_REQUIRED|OTHER)$")
 note:str=Field(min_length=5,max_length=2000)
 evidence_ref:str|None=Field(default=None,max_length=300)
class DecisionIn(BaseModel):
 decision:str=Field(pattern="^(APPROVE|REJECT|REQUEST_INFORMATION)$")
 note:str=Field(default="",max_length=2000)
 valid_until:str|None=None
@app.get("/")
def portal(): return FileResponse(ROOT/"portal"/"index.html")
@app.get("/health")
def health(): return {"service":"pmdc-national-register","status":"ok","mode":"development"}
@app.post("/api/v1/applications",status_code=201)
def submit(payload:ApplicationIn):
 if payload.category != payload.practitioner_type:
  raise HTTPException(422,"The selected register category must match the practitioner type (medical or dental).")
 aid=str(uuid.uuid4()); stamp=now()
 with db() as c:
  c.execute("INSERT INTO applications(id,full_name,email,qualification,institution,graduation_year,category,details,evidence_refs,status,submitted_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",(aid,payload.full_name,payload.email,payload.qualification,payload.institution,payload.graduation_year,payload.category,str({"pathway":payload.registration_pathway,"practitioner_type":payload.practitioner_type,"nre_neb_status":payload.nre_neb_status,"house_job_completed":payload.house_job_completed}), "|".join(payload.evidence_refs),"SUBMITTED",stamp,stamp))
  c.execute("INSERT INTO audit(actor,action,application_id,detail,created_at) VALUES(?,?,?,?,?)",("APPLICANT","APPLICATION_SUBMITTED",aid,payload.category,stamp))
 return {"application_id":aid,"status":"SUBMITTED","message":"Application received for council review. Submission is not a registration or licence."}
@app.get("/api/v1/applications/{application_id}")
def application_status(application_id:str,email:str):
 with db() as c: row=c.execute("SELECT id,status,category,submitted_at,updated_at,decision_note,registration_no FROM applications WHERE id=? AND lower(email)=lower(?)",(application_id,email)).fetchone()
 if not row: raise HTTPException(404,"Application not found.")
 return dict(row)
@app.get("/api/v1/staff/applications")
def list_applications(status:str="",category:str="",limit:int=50,offset:int=0,x_council_token:str|None=Header(default=None)):
 staff_auth(x_council_token)
 if limit<1 or limit>100: raise HTTPException(422,"limit must be between 1 and 100.")
 if offset<0: raise HTTPException(422,"offset must be zero or greater.")
 with db() as c:
  filters="WHERE (?='' OR status=?) AND (?='' OR category=?)"
  params=(status,status,category,category)
  total=c.execute("SELECT COUNT(*) FROM applications "+filters,params).fetchone()[0]
  rows=c.execute("SELECT id,full_name,email,qualification,institution,graduation_year,category,details,evidence_refs,status,submitted_at FROM applications "+filters+" ORDER BY submitted_at DESC,id DESC LIMIT ? OFFSET ?",(*params,limit,offset)).fetchall()
 return {"applications":[dict(r) for r in rows],"total":total,"limit":limit,"offset":offset}

@app.post("/api/v1/staff/applications/{application_id}/review-notes",status_code=201)
def add_review_note(application_id:str,payload:ReviewNoteIn,x_council_token:str|None=Header(default=None)):
 staff_auth(x_council_token)
 with db() as c:
  row=c.execute("SELECT id,status FROM applications WHERE id=?",(application_id,)).fetchone()
  if not row: raise HTTPException(404,"Application not found.")
  detail=payload.outcome+" | "+payload.note
  if payload.evidence_ref: detail+=" | evidence_ref="+payload.evidence_ref
  c.execute("INSERT INTO audit(actor,action,application_id,detail,created_at) VALUES(?,?,?,?,?)",("COUNCIL_REVIEWER","APPLICATION_REVIEW_NOTE",application_id,detail,now()))
 return {"application_id":application_id,"application_status":row["status"],"review_outcome":payload.outcome,"message":"Review note recorded; this action does not approve, reject or register the applicant."}

@app.get("/api/v1/staff/applications/{application_id}/audit")
def application_audit(application_id:str,x_council_token:str|None=Header(default=None)):
 staff_auth(x_council_token)
 with db() as c:
  row=c.execute("SELECT id FROM applications WHERE id=?",(application_id,)).fetchone()
  if not row: raise HTTPException(404,"Application not found.")
  events=c.execute("SELECT actor,action,detail,created_at FROM audit WHERE application_id=? ORDER BY id",(application_id,)).fetchall()
 return {"application_id":application_id,"events":[dict(e) for e in events]}
@app.post("/api/v1/staff/applications/{application_id}/decision")
def decide(application_id:str,payload:DecisionIn,x_council_token:str|None=Header(default=None)):
 staff_auth(x_council_token)
 with db() as c:
  row=c.execute("SELECT * FROM applications WHERE id=?",(application_id,)).fetchone()
  if not row: raise HTTPException(404,"Application not found.")
  if row["status"] in ("APPROVED","REJECTED"): raise HTTPException(409,"Finalised applications cannot be changed through this endpoint.")
  status={"APPROVE":"APPROVED","REJECT":"REJECTED","REQUEST_INFORMATION":"INFORMATION_REQUIRED"}[payload.decision]
  reg=None
  if payload.decision=="APPROVE":
   reg="PMDC-"+datetime.now(timezone.utc).strftime("%Y")+"-"+uuid.uuid4().hex[:8].upper()
   c.execute("INSERT INTO register(registration_no,application_id,full_name,qualification,institution,category,status,issued_at,valid_until) VALUES(?,?,?,?,?,?,?,?,?)",(reg,application_id,row["full_name"],row["qualification"],row["institution"],row["category"],"ACTIVE",now(),payload.valid_until))
  c.execute("UPDATE applications SET status=?,decision_note=?,registration_no=?,updated_at=? WHERE id=?",(status,payload.note,reg,now(),application_id))
  c.execute("INSERT INTO audit(actor,action,application_id,detail,created_at) VALUES(?,?,?,?,?)",("COUNCIL_STAFF",status,application_id,payload.note,now()))
 return {"application_id":application_id,"status":status,"registration_no":reg}
@app.get("/api/v1/register/verify/{registration_no}")
def verify(registration_no:str):
 with db() as c: row=c.execute("SELECT registration_no,full_name,qualification,institution,category,status,issued_at,valid_until FROM register WHERE registration_no=?",(registration_no.upper(),)).fetchone()
 if not row: raise HTTPException(404,"No matching entry in this development register.")
 record=dict(row)
 if record["status"]=="ACTIVE" and is_expired(record["valid_until"]): record["status"]="EXPIRED"
 return {"record":record,"verification_source":"Pakistan Medical & Dental Council National Register development register","legal_notice":"Verify against the council's official register. This demonstrator is not the statutory register."}
class RegisterActionIn(BaseModel):
 reason:str=Field(min_length=5,max_length=2000)
 valid_until:str|None=None

@app.post("/api/v1/staff/register/{registration_no}/status")
def change_register_status(registration_no:str,payload:RegisterActionIn,status:str,x_council_token:str|None=Header(default=None)):
 staff_auth(x_council_token)
 if status not in ("SUSPENDED","ACTIVE","CANCELLED"):
  raise HTTPException(422,"Allowed status values are SUSPENDED, ACTIVE and CANCELLED.")
 with db() as c:
  row=c.execute("SELECT registration_no,status,application_id FROM register WHERE registration_no=?",(registration_no.upper(),)).fetchone()
  if not row: raise HTTPException(404,"Registration not found.")
  current=row["status"]
  allowed={"ACTIVE":{"SUSPENDED","CANCELLED"},"SUSPENDED":{"ACTIVE","CANCELLED"},"CANCELLED":set()}
  if status not in allowed.get(current,set()):
   raise HTTPException(409,f"Transition from {current} to {status} is not permitted.")
  c.execute("UPDATE register SET status=? WHERE registration_no=?",(status,registration_no.upper()))
  c.execute("INSERT INTO audit(actor,action,application_id,detail,created_at) VALUES(?,?,?,?,?)",("COUNCIL_STAFF","REGISTER_"+status,row["application_id"],payload.reason,now()))
 return {"registration_no":registration_no.upper(),"status":status,"message":"Register status updated by council staff."}

@app.post("/api/v1/staff/register/{registration_no}/renew")
def renew_registration(registration_no:str,payload:RegisterActionIn,x_council_token:str|None=Header(default=None)):
 staff_auth(x_council_token)
 if not payload.valid_until:
  raise HTTPException(422,"valid_until is required for renewal.")
 try:
  expiry=datetime.fromisoformat(payload.valid_until.replace("Z","+00:00"))
 except ValueError:
  raise HTTPException(422,"valid_until must be an ISO-8601 date or datetime.")
 if expiry.date()<=datetime.now(timezone.utc).date():
  raise HTTPException(422,"Renewal validity must end in the future.")
 with db() as c:
  row=c.execute("SELECT application_id,status FROM register WHERE registration_no=?",(registration_no.upper(),)).fetchone()
  if not row: raise HTTPException(404,"Registration not found.")
  if row["status"]!="ACTIVE":
   raise HTTPException(409,"Only active registrations can be renewed. Resolve the register status through council process first.")
  c.execute("UPDATE register SET valid_until=? WHERE registration_no=?",(payload.valid_until,registration_no.upper()))
  c.execute("INSERT INTO audit(actor,action,application_id,detail,created_at) VALUES(?,?,?,?,?)",("COUNCIL_STAFF","REGISTER_RENEWED",row["application_id"],payload.reason+" | valid_until="+payload.valid_until,now()))
 return {"registration_no":registration_no.upper(),"status":"ACTIVE","valid_until":payload.valid_until}

@app.get("/api/v1/staff/register/{registration_no}/audit")
def register_audit(registration_no:str,x_council_token:str|None=Header(default=None)):
 staff_auth(x_council_token)
 with db() as c:
  row=c.execute("SELECT application_id FROM register WHERE registration_no=?",(registration_no.upper(),)).fetchone()
  if not row: raise HTTPException(404,"Registration not found.")
  events=c.execute("SELECT actor,action,detail,created_at FROM audit WHERE application_id=? ORDER BY id",(row["application_id"],)).fetchall()
 return {"registration_no":registration_no.upper(),"events":[dict(e) for e in events]}

@app.get("/api/v1/register")
def public_register(q:str="",category:str=""):
 with db() as c:
  rows=c.execute("SELECT registration_no,full_name,qualification,institution,category,status,valid_until FROM register WHERE status='ACTIVE' AND (valid_until IS NULL OR date(valid_until)>=date('now')) AND (full_name LIKE ? OR registration_no LIKE ?) AND (?='' OR category=?) ORDER BY full_name LIMIT 100",("%"+q+"%","%"+q+"%",category,category)).fetchall()
 return {"records":[dict(r) for r in rows],"count":len(rows),"notice":"Public verification fields only; no CNIC, contact details, documents or private application data."}
