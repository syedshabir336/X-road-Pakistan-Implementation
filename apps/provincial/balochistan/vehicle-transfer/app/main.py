"""Vehicle registration and ownership-transfer service for the Balochistan replacement platform.

Synthetic references are used in development. Production deployment must replace the
shared-secret biometric adapter with the authority-approved provider trust model.
"""
import hashlib
import hmac
import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

APP_DIR = Path(__file__).resolve().parent
DB_PATH = os.getenv("DB_PATH", str(APP_DIR / "vehicle-registry.sqlite3"))
AGENCY_TOKEN = os.getenv("AGENCY_TOKEN", "")
BIOMETRIC_PROVIDER_TOKEN = os.getenv("BIOMETRIC_PROVIDER_TOKEN", "")
BIOMETRIC_PROVIDER_SECRET = os.getenv("BIOMETRIC_PROVIDER_SECRET", "")

app = FastAPI(
    title="Balochistan Vehicle Registry and Ownership Transfer",
    version="0.2.0",
    description="Replacement-platform vehicle registry, transfer workflow and audit trail.",
)


def now():
    return datetime.now(timezone.utc).isoformat()


def db():
    con = sqlite3.connect(DB_PATH, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con


@app.on_event("startup")
def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS vehicles (
            registration_reference TEXT PRIMARY KEY,
            chassis_reference TEXT NOT NULL UNIQUE,
            owner_reference TEXT NOT NULL,
            record_status TEXT NOT NULL DEFAULT 'ACTIVE',
            tax_status TEXT NOT NULL DEFAULT 'CLEAR',
            hold_status TEXT NOT NULL DEFAULT 'CLEAR',
            source TEXT NOT NULL DEFAULT 'MIGRATED',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS applications (
            id TEXT PRIMARY KEY,
            registration_reference TEXT NOT NULL,
            chassis_reference TEXT NOT NULL,
            seller_reference TEXT NOT NULL,
            buyer_reference TEXT NOT NULL,
            payload TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY(registration_reference) REFERENCES vehicles(registration_reference)
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS biometric_events (
            event_id TEXT PRIMARY KEY,
            application_id TEXT NOT NULL,
            party_reference TEXT NOT NULL,
            provider_reference TEXT NOT NULL,
            outcome TEXT NOT NULL,
            verified_at TEXT NOT NULL,
            received_at TEXT NOT NULL,
            FOREIGN KEY(application_id) REFERENCES applications(id)
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS ownership_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            registration_reference TEXT NOT NULL,
            previous_owner_reference TEXT NOT NULL,
            new_owner_reference TEXT NOT NULL,
            transfer_reference TEXT NOT NULL UNIQUE,
            changed_at TEXT NOT NULL
        )""")
        con.execute("""CREATE TABLE IF NOT EXISTS audit_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            application_id TEXT NOT NULL,
            actor TEXT NOT NULL,
            action TEXT NOT NULL,
            detail TEXT NOT NULL,
            created_at TEXT NOT NULL
        )""")


def agency_auth(token):
    if not AGENCY_TOKEN:
        raise HTTPException(503, "Agency staff actions are disabled: configure an agency-managed credential")
    if not token or not hmac.compare_digest(token, AGENCY_TOKEN):
        raise HTTPException(401, "Invalid agency credential")


def provider_auth(token):
    if not BIOMETRIC_PROVIDER_TOKEN or not BIOMETRIC_PROVIDER_SECRET:
        raise HTTPException(503, "Biometric provider adapter is not configured")
    if not token or not hmac.compare_digest(token, BIOMETRIC_PROVIDER_TOKEN):
        raise HTTPException(401, "Invalid biometric provider credential")


def record_event(con, app_id, actor, action, detail):
    con.execute(
        "INSERT INTO audit_events(application_id,actor,action,detail,created_at) VALUES(?,?,?,?,?)",
        (app_id, actor, action, json.dumps(detail, sort_keys=True), now()),
    )


def get_record(con, ref):
    row = con.execute("SELECT * FROM applications WHERE id=?", (ref,)).fetchone()
    if not row:
        raise HTTPException(404, "Transfer application not found")
    return row


def public_record(row):
    return {
        "reference": row["id"],
        "registration_reference": row["registration_reference"],
        "status": row["status"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def biometric_signature(event_id, transfer_reference, party_reference, provider_reference, outcome, verified_at):
    """Canonical HMAC helper for adapter tests; production should use asymmetric signatures."""
    message = "|".join((event_id, transfer_reference, party_reference, provider_reference, outcome, verified_at))
    return hmac.new(BIOMETRIC_PROVIDER_SECRET.encode(), message.encode(), hashlib.sha256).hexdigest()


@app.get("/", response_class=HTMLResponse)
def portal():
    return """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Vehicle ownership transfer</title><style>body{font:16px system-ui;max-width:820px;margin:2rem auto;padding:0 1rem}label{display:block;margin:.7rem 0}input,button{font:inherit;padding:.55rem;max-width:100%;box-sizing:border-box}input{width:100%}fieldset{margin:1rem 0;padding:1rem}pre{white-space:pre-wrap;background:#eee;padding:1rem}.notice{background:#eef4ff;padding:1rem}</style></head><body>
<h1>Vehicle ownership transfer</h1><p class="notice"><b>Replacement platform test environment.</b> Enter synthetic references only. This interface does not collect CNICs or biometric data. A transfer can complete only for a vehicle already present in the replacement registry and after verified seller and buyer identity evidence and authorised Excise approval.</p>
<form id="f"><fieldset><legend>Apply for transfer</legend><label>Registration reference<input name="registration_reference" required placeholder="SYNTH-REG-001"></label><label>Chassis reference<input name="chassis_reference" required placeholder="SYNTH-CHASSIS-001"></label><label>Current owner reference<input name="seller_reference" required placeholder="SYNTH-SELLER-001"></label><label>New owner reference<input name="buyer_reference" required placeholder="SYNTH-BUYER-001"></label><button>Create transfer application</button></fieldset></form>
<fieldset><legend>Track application</legend><label>Application reference<input id="ref" placeholder="VEH-..."></label><button id="check" type="button">Check status</button></fieldset><pre id="out" aria-live="polite">Results appear here.</pre><a href="/docs">API documentation</a></body><script>
const out=document.getElementById('out'),show=x=>out.textContent=JSON.stringify(x,null,2);
document.getElementById('f').onsubmit=async e=>{e.preventDefault();const b=Object.fromEntries(new FormData(e.target));try{const r=await fetch('/api/v1/transfers',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)}),j=await r.json();show(j);if(r.ok)document.getElementById('ref').value=j.reference}catch(_){show({error:'Request failed'})}};
document.getElementById('check').onclick=async()=>{const x=document.getElementById('ref').value.trim();if(!x)return show({error:'Enter a reference'});const r=await fetch('/api/v1/transfers/'+encodeURIComponent(x));show(await r.json())};
</script></html>"""


@app.get("/health")
def health():
    return {"service": "balochistan-vehicle-registry", "status": "operational", "registry": "platform-owned", "biometric_provider_configured": bool(BIOMETRIC_PROVIDER_TOKEN and BIOMETRIC_PROVIDER_SECRET)}


class VehicleImport(BaseModel):
    registration_reference: str = Field(min_length=4, max_length=80)
    chassis_reference: str = Field(min_length=4, max_length=100)
    owner_reference: str = Field(min_length=4, max_length=80)
    tax_status: str = Field(default="CLEAR", pattern="^(CLEAR|DUE|DISPUTED)$")
    hold_status: str = Field(default="CLEAR", pattern="^(CLEAR|THEFT_HOLD|COURT_HOLD|LIEN_HOLD|OTHER_HOLD)$")
    source: str = Field(default="MIGRATED", pattern="^(MIGRATED|NEW_REGISTRATION|CORRECTED)$")


class VehicleTransfer(BaseModel):
    registration_reference: str = Field(min_length=4, max_length=80)
    chassis_reference: str = Field(min_length=4, max_length=100)
    seller_reference: str = Field(min_length=4, max_length=80)
    buyer_reference: str = Field(min_length=4, max_length=80)


class BiometricAssertion(BaseModel):
    event_id: str = Field(min_length=8, max_length=120)
    transfer_reference: str = Field(min_length=8, max_length=80)
    party_reference: str = Field(min_length=4, max_length=80)
    provider_reference: str = Field(min_length=4, max_length=120)
    outcome: str = Field(pattern="^(VERIFIED|FAILED)$")
    verified_at: str = Field(min_length=10, max_length=40)
    signature: str = Field(min_length=64, max_length=64)


@app.post("/api/v1/registry/vehicles", status_code=201)
def import_vehicle(body: VehicleImport, x_agency_token: str | None = Header(default=None)):
    agency_auth(x_agency_token)
    stamp = now()
    with db() as con:
        try:
            con.execute(
                """INSERT INTO vehicles(registration_reference,chassis_reference,owner_reference,record_status,tax_status,hold_status,source,created_at,updated_at)
                   VALUES(?,?,?,'ACTIVE',?,?,?,?,?)""",
                (body.registration_reference, body.chassis_reference, body.owner_reference, body.tax_status, body.hold_status, body.source, stamp, stamp),
            )
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Registration or chassis reference already exists")
    return {"registration_reference": body.registration_reference, "record_status": "ACTIVE", "source": body.source}


@app.get("/api/v1/registry/vehicles/{registration_reference}")
def vehicle_record(registration_reference: str, x_agency_token: str | None = Header(default=None)):
    agency_auth(x_agency_token)
    with db() as con:
        row = con.execute("SELECT * FROM vehicles WHERE registration_reference=?", (registration_reference,)).fetchone()
        if not row:
            raise HTTPException(404, "Vehicle not found")
        return {k: row[k] for k in ("registration_reference", "chassis_reference", "owner_reference", "record_status", "tax_status", "hold_status", "source", "updated_at")}


@app.post("/api/v1/transfers", status_code=201)
def create(body: VehicleTransfer):
    if body.seller_reference == body.buyer_reference:
        raise HTTPException(422, "Seller and buyer must be distinct parties")
    with db() as con:
        vehicle = con.execute("SELECT * FROM vehicles WHERE registration_reference=?", (body.registration_reference,)).fetchone()
        if not vehicle:
            raise HTTPException(404, "Vehicle is not present in the replacement registry; complete controlled migration or registration first")
        if vehicle["chassis_reference"] != body.chassis_reference:
            raise HTTPException(409, "Chassis reference does not match the registry record")
        if vehicle["owner_reference"] != body.seller_reference:
            raise HTTPException(409, "Seller does not match the current registered owner")
        if vehicle["record_status"] != "ACTIVE":
            raise HTTPException(409, "Vehicle record is not active")
        if vehicle["tax_status"] != "CLEAR" or vehicle["hold_status"] != "CLEAR":
            raise HTTPException(409, "Vehicle has outstanding tax or a legal/administrative hold")
        ref = "VEH-" + uuid.uuid4().hex[:24].upper()
        stamp = now()
        con.execute(
            "INSERT INTO applications VALUES(?,?,?,?,?,?,?,?,?)",
            (ref, body.registration_reference, body.chassis_reference, body.seller_reference, body.buyer_reference, body.model_dump_json(), "BIOMETRIC_VERIFICATION_PENDING", stamp, stamp),
        )
        record_event(con, ref, "applicant", "TRANSFER_REQUEST_SUBMITTED", {"registration_reference": body.registration_reference})
    return {"reference": ref, "status": "BIOMETRIC_VERIFICATION_PENDING", "notice": "Application accepted into the replacement registry workflow; ownership remains with the seller until final approval."}


@app.post("/api/v1/transfers/{ref}/biometric-events", status_code=201)
def accept_biometric_event(ref: str, body: BiometricAssertion, x_biometric_provider_token: str | None = Header(default=None)):
    provider_auth(x_biometric_provider_token)
    if body.transfer_reference != ref:
        raise HTTPException(422, "Transfer reference mismatch")
    expected = biometric_signature(body.event_id, body.transfer_reference, body.party_reference, body.provider_reference, body.outcome, body.verified_at)
    if not hmac.compare_digest(expected, body.signature):
        raise HTTPException(401, "Biometric assertion signature is invalid")
    try:
        verified_at = datetime.fromisoformat(body.verified_at.replace("Z", "+00:00"))
        if verified_at.tzinfo is None:
            raise ValueError("timezone required")
        age_seconds = (datetime.now(timezone.utc) - verified_at.astimezone(timezone.utc)).total_seconds()
    except ValueError:
        raise HTTPException(422, "Biometric verification timestamp must be timezone-aware ISO-8601")
    if age_seconds > 900 or age_seconds < -60:
        raise HTTPException(422, "Biometric assertion is outside the 15-minute freshness window")
    with db() as con:
        row = get_record(con, ref)
        if row["status"] not in {"BIOMETRIC_VERIFICATION_PENDING", "BIOMETRIC_VERIFICATION_FAILED", "MORE_INFORMATION"}:
            raise HTTPException(409, "Transfer is not accepting biometric evidence")
        if body.party_reference not in {row["seller_reference"], row["buyer_reference"]}:
            raise HTTPException(422, "Biometric event party is not a transfer party")
        try:
            con.execute(
                "INSERT INTO biometric_events VALUES(?,?,?,?,?,?,?)",
                (body.event_id, ref, body.party_reference, body.provider_reference, body.outcome, body.verified_at, now()),
            )
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Biometric event has already been recorded")
        record_event(con, ref, "biometric_provider", "BIOMETRIC_" + body.outcome, {"party_reference": body.party_reference, "provider_reference": body.provider_reference, "event_id": body.event_id})
        events = con.execute("SELECT party_reference,outcome FROM biometric_events WHERE application_id=? ORDER BY received_at,event_id", (ref,)).fetchall()
        latest = {}
        for event in events:
            latest[event["party_reference"]] = event["outcome"]
        verified = {party for party, outcome in latest.items() if outcome == "VERIFIED"}
        failed = {party for party, outcome in latest.items() if outcome == "FAILED"}
        status = "BIOMETRIC_VERIFICATION_FAILED" if failed else ("READY_FOR_EXCISE_REVIEW" if {row["seller_reference"], row["buyer_reference"]}.issubset(verified) else "BIOMETRIC_VERIFICATION_PENDING")
        con.execute("UPDATE applications SET status=?,updated_at=? WHERE id=?", (status, now(), ref))
    return {"reference": ref, "status": status, "verified_parties": len(verified), "required_parties": 2}


@app.post("/api/v1/transfers/{ref}/review")
def review(ref: str, decision: str, note: str = "", x_agency_token: str | None = Header(default=None)):
    agency_auth(x_agency_token)
    if decision not in {"MORE_INFORMATION", "REJECTED", "APPROVED"}:
        raise HTTPException(422, "Unsupported Excise decision")
    with db() as con:
        con.execute("BEGIN IMMEDIATE")
        row = get_record(con, ref)
        if decision == "APPROVED":
            if row["status"] != "READY_FOR_EXCISE_REVIEW":
                raise HTTPException(409, "Approval requires verified biometric events for both seller and buyer")
            vehicle = con.execute("SELECT * FROM vehicles WHERE registration_reference=?", (row["registration_reference"],)).fetchone()
            if not vehicle or vehicle["chassis_reference"] != row["chassis_reference"] or vehicle["owner_reference"] != row["seller_reference"]:
                raise HTTPException(409, "Registry ownership or vehicle identity changed; reconcile before approval")
            if vehicle["record_status"] != "ACTIVE" or vehicle["tax_status"] != "CLEAR" or vehicle["hold_status"] != "CLEAR":
                raise HTTPException(409, "Vehicle is not eligible for transfer")
            stamp = now()
            con.execute("UPDATE vehicles SET owner_reference=?,updated_at=? WHERE registration_reference=? AND owner_reference=?",
                        (row["buyer_reference"], stamp, row["registration_reference"], row["seller_reference"]))
            if con.total_changes < 1:
                raise HTTPException(409, "Concurrent ownership update detected")
            con.execute("INSERT INTO ownership_history(registration_reference,previous_owner_reference,new_owner_reference,transfer_reference,changed_at) VALUES(?,?,?,?,?)",
                        (row["registration_reference"], row["seller_reference"], row["buyer_reference"], ref, stamp))
            con.execute("UPDATE applications SET status='COMPLETED',updated_at=? WHERE id=?", (stamp, ref))
            record_event(con, ref, "excise_officer", "OWNERSHIP_TRANSFER_COMPLETED", {"registration_reference": row["registration_reference"], "new_owner_reference": row["buyer_reference"]})
            return {"reference": ref, "status": "COMPLETED", "owner_reference": row["buyer_reference"], "notice": "Ownership updated in the replacement platform registry."}
        if row["status"] not in {"BIOMETRIC_VERIFICATION_PENDING", "BIOMETRIC_VERIFICATION_FAILED", "READY_FOR_EXCISE_REVIEW", "MORE_INFORMATION"}:
            raise HTTPException(409, "Transfer is not reviewable")
        new_status = "MORE_INFORMATION" if decision == "MORE_INFORMATION" else "REJECTED"
        con.execute("UPDATE applications SET status=?,updated_at=? WHERE id=?", (new_status, now(), ref))
        record_event(con, ref, "excise_officer", "TRANSFER_" + decision, {"note": note[:500]})
    return {"reference": ref, "status": new_status}


@app.get("/api/v1/transfers/{ref}")
def status(ref: str):
    with db() as con:
        return public_record(get_record(con, ref))


@app.get("/api/v1/transfers/{ref}/history")
def transfer_history(ref: str, x_agency_token: str | None = Header(default=None)):
    agency_auth(x_agency_token)
    with db() as con:
        get_record(con, ref)
        rows = con.execute("SELECT actor,action,detail,created_at FROM audit_events WHERE application_id=? ORDER BY id", (ref,)).fetchall()
        return {"reference": ref, "events": [{"actor": r["actor"], "action": r["action"], "detail": json.loads(r["detail"]), "created_at": r["created_at"]} for r in rows]}


@app.get("/api/v1/registry/vehicles/{registration_reference}/ownership-history")
def ownership_history(registration_reference: str, x_agency_token: str | None = Header(default=None)):
    agency_auth(x_agency_token)
    with db() as con:
        rows = con.execute("SELECT previous_owner_reference,new_owner_reference,transfer_reference,changed_at FROM ownership_history WHERE registration_reference=? ORDER BY id", (registration_reference,)).fetchall()
        return {"registration_reference": registration_reference, "transfers": [dict(r) for r in rows]}
