"""Agency-local synthetic police-record disclosure service.

Production mode requires verified OIDC and a trusted X-Road ingress. The
synthetic demo mode is disabled unless explicitly enabled.
"""
import hashlib
import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import jwt
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator
from jwt import PyJWKClient

AGENCIES = {"FIA", "NCCIA", "ISLAMABAD_POLICE", "BALOCHISTAN_POLICE"}
PURPOSES = {"RELATED_INVESTIGATION", "COURT_ORDER_COMPLIANCE", "LAWFUL_INTER_AGENCY_ASSISTANCE", "MISSING_PERSONS_INVESTIGATION"}
RECORD_CLASSES = {"FIR_METADATA", "ALLEGATION_SUMMARY", "INVESTIGATION_STATUS", "ARREST_STATUS", "WARRANT_STATUS", "COURT_DISPOSITION"}
FIELDS = {"fir_reference", "issuing_agency", "police_station_code", "registration_date", "occurrence_date", "legal_sections", "case_status", "party_reference", "party_role", "arrest_status", "warrant_status", "court_disposition"}
DISCLOSABLE = FIELDS - {"party_reference", "party_role"}
AGENCY = os.getenv("POLICE_EXCHANGE_AGENCY", "FIA")
DATABASE = os.getenv("POLICE_EXCHANGE_DATABASE_URL", "sqlite:///./police_exchange_synthetic.db")
OIDC_ISSUER = os.getenv("POLICE_EXCHANGE_OIDC_ISSUER", "")
OIDC_AUDIENCE = os.getenv("POLICE_EXCHANGE_OIDC_AUDIENCE", "pakistan-police-record-exchange")
OIDC_JWKS_URL = os.getenv("POLICE_EXCHANGE_OIDC_JWKS_URL", "")
XROAD_CLIENT_AGENCY_MAP = json.loads(os.getenv("POLICE_EXCHANGE_XROAD_CLIENT_AGENCY_MAP", "{}"))
DEMO = os.getenv("POLICE_EXCHANGE_ALLOW_SYNTHETIC_DEMO", "false").lower() == "true"

if AGENCY not in AGENCIES:
    raise RuntimeError("POLICE_EXCHANGE_AGENCY must name one configured agency.")

app = FastAPI(title=f"{AGENCY} Police Record Exchange (synthetic)", version="1.0.0")
_jwks = PyJWKClient(OIDC_JWKS_URL, cache_keys=True) if OIDC_JWKS_URL else None


def now():
    return datetime.now(timezone.utc).isoformat()


def connect():
    if DATABASE.startswith("sqlite:///"):
        path = DATABASE.removeprefix("sqlite:///")
        db = sqlite3.connect(path, timeout=10)
    elif DATABASE == "sqlite:///:memory:":
        db = sqlite3.connect(":memory:", timeout=10)
    else:
        raise RuntimeError("This first increment supports agency-local SQLite only; configure a production database adapter before deployment.")
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db


def init_db():
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS fir_records (
          record_id TEXT PRIMARY KEY, fir_reference TEXT NOT NULL UNIQUE,
          station_code TEXT NOT NULL, registration_date TEXT NOT NULL,
          occurrence_date TEXT, legal_sections TEXT NOT NULL,
          case_status TEXT NOT NULL, arrest_status TEXT NOT NULL,
          warrant_status TEXT NOT NULL, court_disposition TEXT NOT NULL,
          data_classification TEXT NOT NULL CHECK(data_classification='SYNTHETIC')
        );
        CREATE TABLE IF NOT EXISTS disclosure_requests (
          request_id TEXT PRIMARY KEY, idempotency_key TEXT NOT NULL UNIQUE,
          requester_agency TEXT NOT NULL, requester_officer TEXT NOT NULL,
          agency_case_ref TEXT NOT NULL, source_agency TEXT NOT NULL,
          fir_reference TEXT NOT NULL, purpose TEXT NOT NULL,
          legal_authority_ref TEXT NOT NULL, requested_fields TEXT NOT NULL,
          requested_record_classes TEXT NOT NULL, reason TEXT NOT NULL,
          state TEXT NOT NULL, decision_officer TEXT, decision_reason TEXT,
          approved_fields TEXT, created_at TEXT NOT NULL, decided_at TEXT
        );
        CREATE TABLE IF NOT EXISTS audit_events (
          sequence INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT NOT NULL UNIQUE,
          actor TEXT NOT NULL, agency TEXT NOT NULL, action TEXT NOT NULL,
          request_id TEXT, field_scope TEXT NOT NULL, occurred_at TEXT NOT NULL,
          previous_digest TEXT NOT NULL, digest TEXT NOT NULL UNIQUE
        );
        """)
        db.commit()


def audit(db, actor, action, request_id=None, field_scope=()):
    previous = db.execute("SELECT digest FROM audit_events ORDER BY sequence DESC LIMIT 1").fetchone()
    previous_digest = previous["digest"] if previous else "GENESIS"
    event = {"event_id": str(uuid.uuid4()), "actor": actor, "agency": AGENCY,
             "action": action, "request_id": request_id,
             "field_scope": sorted(field_scope), "occurred_at": now(),
             "previous_digest": previous_digest}
    digest = hashlib.sha256(json.dumps(event, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    db.execute("""INSERT INTO audit_events
      (event_id,actor,agency,action,request_id,field_scope,occurred_at,previous_digest,digest)
      VALUES (?,?,?,?,?,?,?,?,?)""",
      (event["event_id"], actor, AGENCY, action, request_id,
       json.dumps(event["field_scope"]), event["occurred_at"], previous_digest, digest))
    return digest


class DisclosureRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    requesting_officer_ref: str = Field(min_length=1, max_length=100)
    agency_case_ref: str = Field(min_length=1, max_length=100)
    issuing_agency: Literal["FIA", "NCCIA", "ISLAMABAD_POLICE", "BALOCHISTAN_POLICE"]
    police_station_code: str = Field(min_length=1, max_length=40)
    fir_year: int = Field(ge=1900, le=2100)
    purpose: Literal["RELATED_INVESTIGATION", "COURT_ORDER_COMPLIANCE", "LAWFUL_INTER_AGENCY_ASSISTANCE", "MISSING_PERSONS_INVESTIGATION"]
    legal_authority_ref: str = Field(min_length=1, max_length=160)
    requested_record_classes: list[str] = Field(min_length=1, max_length=4)
    requested_fields: list[str] = Field(min_length=1, max_length=12)
    reason: str = Field(min_length=20, max_length=1000)

    @model_validator(mode="after")
    def validate_scopes(self):
        if len(set(self.requested_fields)) != len(self.requested_fields) or not set(self.requested_fields) <= FIELDS:
            raise ValueError("Unknown or duplicate requested fields.")
        if len(set(self.requested_record_classes)) != len(self.requested_record_classes) or not set(self.requested_record_classes) <= RECORD_CLASSES:
            raise ValueError("Unknown or duplicate record classes.")
        return self


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["APPROVE", "PARTIAL", "DENY"]
    source_officer_ref: str = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=20, max_length=1000)
    approved_fields: list[str]

    @model_validator(mode="after")
    def validate_fields(self):
        if len(set(self.approved_fields)) != len(self.approved_fields) or not set(self.approved_fields) <= FIELDS:
            raise ValueError("Unknown or duplicate approved fields.")
        return self


def actor_context(authorization: str | None = Header(default=None), x_demo_actor: str | None = Header(default=None)):
    if DEMO:
        if x_demo_actor not in {"demo-requesting-officer", "demo-source-officer"}:
            raise HTTPException(401, "Synthetic demo actor required.")
        return {"sub": x_demo_actor, "agency": AGENCY if x_demo_actor == "demo-source-officer" else "NCCIA", "roles": ["POLICE_OFFICER", "DISCLOSURE_OFFICER"]}
    if not (_jwks and OIDC_ISSUER and authorization and authorization.startswith("Bearer ")):
        raise HTTPException(503, "Verified OIDC identity is not configured; request denied.")
    try:
        token = authorization[7:]
        key = _jwks.get_signing_key_from_jwt(token).key
        claims = jwt.decode(token, key, algorithms=["RS256"], issuer=OIDC_ISSUER,
                            audience=OIDC_AUDIENCE, options={"require": ["exp", "iat", "sub", "iss", "aud"]})
        if (not isinstance(claims.get("roles"), list) or claims.get("session_active") is not True
                or claims.get("appointment_active") is not True or claims.get("agency") not in AGENCIES):
            raise ValueError("Missing active session, active appointment, agency, or roles.")
        return claims
    except Exception as exc:
        raise HTTPException(401, "OIDC access token validation failed.") from exc


def require_xroad(x_road_client: str = Header(alias="X-Road-Client"),
                  x_road_purpose: str = Header(alias="X-Road-Purpose")):
    if not XROAD_CLIENT_AGENCY_MAP:
        raise HTTPException(503, "Trusted X-Road client-to-agency map is not configured.")
    if x_road_client not in XROAD_CLIENT_AGENCY_MAP or XROAD_CLIENT_AGENCY_MAP[x_road_client] not in AGENCIES or not x_road_purpose.strip():
        raise HTTPException(403, "X-Road client or purpose is not authorised.")
    return x_road_client


@app.on_event("startup")
def startup():
    init_db()


@app.get("/review", include_in_schema=False)
def review_dashboard():
    """Serve the source-agency review UI from this service."""
    dashboard = Path(__file__).resolve().parent.parent / "dashboard" / "index.html"
    return FileResponse(dashboard, media_type="text/html")


@app.get("/health/ready")
def readiness():
    try:
        with connect() as db:
            db.execute("SELECT 1").fetchone()
        return {"status": "ready", "agency": AGENCY, "data_classification": "SYNTHETIC"}
    except Exception as exc:
        raise HTTPException(503, "Agency-local database unavailable.") from exc


@app.post("/api/v1/police-records/firs/{fir_reference}/disclosure-requests", status_code=202)
def request_disclosure(fir_reference: str, body: DisclosureRequest,
                       idempotency_key: str = Header(alias="Idempotency-Key", min_length=16, max_length=128),
                       client: str = Depends(require_xroad), actor: dict = Depends(actor_context)):
    officer = actor.get("sub")
    if not isinstance(officer, str) or not officer or body.requesting_officer_ref != officer:
        raise HTTPException(403, "Requesting officer must match the authenticated human identity.")
    if (body.issuing_agency != AGENCY or actor.get("agency") not in AGENCIES
        or actor.get("agency") == AGENCY or actor.get("agency") != XROAD_CLIENT_AGENCY_MAP[client]):
        raise HTTPException(403, "Only an authenticated officer of a distinct requesting agency may request this source record.")
    with connect() as db:
        existing = db.execute("SELECT * FROM disclosure_requests WHERE idempotency_key=?", (idempotency_key,)).fetchone()
        if existing:
            if existing["requester_officer"] != officer or existing["fir_reference"] != fir_reference:
                raise HTTPException(409, "Idempotency key already used for a different request.")
            return {"request_id": existing["request_id"], "status": existing["state"], "data_classification": "SYNTHETIC"}
        record = db.execute("SELECT record_id,station_code,registration_date FROM fir_records WHERE fir_reference=?", (fir_reference,)).fetchone()
        if (not record or record["station_code"] != body.police_station_code
            or not record["registration_date"].startswith(str(body.fir_year))):
            raise HTTPException(404, "Record not found or not disclosable.")
        request_id = str(uuid.uuid4())
        db.execute("""INSERT INTO disclosure_requests
          (request_id,idempotency_key,requester_agency,requester_officer,agency_case_ref,source_agency,
           fir_reference,purpose,legal_authority_ref,requested_fields,requested_record_classes,reason,state,created_at)
          VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
          (request_id,idempotency_key,client,officer,body.agency_case_ref,AGENCY,fir_reference,
           body.purpose,body.legal_authority_ref,json.dumps(body.requested_fields),
           json.dumps(body.requested_record_classes),body.reason,"PENDING_SOURCE_REVIEW",now()))
        audit(db, officer, "DISCLOSURE_REQUEST_CREATED", request_id, body.requested_fields)
        db.commit()
    return {"request_id": request_id, "status": "PENDING_SOURCE_REVIEW", "data_classification": "SYNTHETIC"}


@app.get("/api/v1/police-records/disclosure-requests/{request_id}")
def get_status(request_id: str, client: str = Depends(require_xroad), actor: dict = Depends(actor_context)):
    with connect() as db:
        row = db.execute("SELECT * FROM disclosure_requests WHERE request_id=?", (request_id,)).fetchone()
        if not row or row["requester_agency"] != client or row["requester_officer"] != actor.get("sub"):
            raise HTTPException(404, "Disclosure request not found.")
        result = {"request_id": row["request_id"], "status": row["state"], "data_classification": "SYNTHETIC"}
        if row["state"] in {"APPROVED", "PARTIALLY_APPROVED", "FULFILLED"}:
            record = db.execute("SELECT * FROM fir_records WHERE fir_reference=?", (row["fir_reference"],)).fetchone()
            approved = json.loads(row["approved_fields"] or "[]")
            allowed = set(approved) & DISCLOSABLE
            values = {"fir_reference": record["fir_reference"], "issuing_agency": AGENCY,
                      "police_station_code": record["station_code"], "registration_date": record["registration_date"],
                      "occurrence_date": record["occurrence_date"], "legal_sections": json.loads(record["legal_sections"]),
                      "case_status": record["case_status"], "arrest_status": record["arrest_status"],
                      "warrant_status": record["warrant_status"], "court_disposition": record["court_disposition"]}
            result["disclosure"] = {k: values[k] for k in sorted(allowed) if k in values}
            result["legal_disclaimer"] = "AN_FIR_OR_ALLEGATION_IS_NOT_PROOF_OF_GUILT"
            # Every delivery/read of approved fields is separately attributable.
            audit(db, actor["sub"], "APPROVED_DISCLOSURE_RETRIEVED", request_id, allowed)
            db.commit()
        return result


@app.get("/api/v1/police-records/source-review-queue")
def source_review_queue(client: str = Depends(require_xroad), actor: dict = Depends(actor_context)):
    """List pending requests for the authenticated source-agency disclosure team."""
    if (actor.get("agency") != AGENCY or "DISCLOSURE_OFFICER" not in actor.get("roles", [])
            or XROAD_CLIENT_AGENCY_MAP[client] != AGENCY):
        raise HTTPException(403, "Source-agency disclosure officer role required.")
    with connect() as db:
        rows = db.execute("""SELECT request_id, requester_agency, requester_officer,
            agency_case_ref, fir_reference, purpose, legal_authority_ref,
            requested_fields, requested_record_classes, reason, created_at
            FROM disclosure_requests WHERE source_agency=? AND state='PENDING_SOURCE_REVIEW'
            ORDER BY created_at ASC LIMIT 100""", (AGENCY,)).fetchall()
        return {"agency": AGENCY, "status": "PENDING_SOURCE_REVIEW",
                "items": [{**dict(row),
                    "requested_fields": json.loads(row["requested_fields"]),
                    "requested_record_classes": json.loads(row["requested_record_classes"])}
                    for row in rows],
                "data_classification": "SYNTHETIC"}


@app.post("/api/v1/police-records/disclosure-requests/{request_id}/decision")
def decide(request_id: str, body: Decision, client: str = Depends(require_xroad),
           actor: dict = Depends(actor_context)):
    if actor.get("agency") != AGENCY or "DISCLOSURE_OFFICER" not in actor.get("roles", []):
        raise HTTPException(403, "Source-agency disclosure officer role required.")
    if body.source_officer_ref != actor.get("sub"):
        raise HTTPException(403, "Source officer must match authenticated identity.")
    with connect() as db:
        row = db.execute("SELECT * FROM disclosure_requests WHERE request_id=?", (request_id,)).fetchone()
        if not row or row["source_agency"] != AGENCY or XROAD_CLIENT_AGENCY_MAP[client] != AGENCY:
            raise HTTPException(404, "Disclosure request not found.")
        if actor.get("sub") == row["requester_officer"]:
            raise HTTPException(403, "Requesting officer cannot approve their own disclosure request.")
        if row["state"] != "PENDING_SOURCE_REVIEW":
            raise HTTPException(409, "Disclosure request already decided.")
        requested = set(json.loads(row["requested_fields"]))
        approved = set(body.approved_fields)
        if body.decision == "DENY":
            approved = set()
        elif not approved or not approved <= requested or not approved <= DISCLOSABLE:
            raise HTTPException(422, "Approved fields must be a non-empty subset of requested, disclosable fields.")
        if body.decision == "APPROVE" and approved != requested:
            raise HTTPException(422, "APPROVE must approve the complete requested field set; use PARTIAL.")
        state = {"APPROVE": "APPROVED", "PARTIAL": "PARTIALLY_APPROVED", "DENY": "DENIED"}[body.decision]
        updated = db.execute("""UPDATE disclosure_requests SET state=?,decision_officer=?,decision_reason=?,approved_fields=?,decided_at=?
          WHERE request_id=? AND state='PENDING_SOURCE_REVIEW'""",
          (state, actor["sub"], body.reason, json.dumps(sorted(approved)), now(), request_id))
        if updated.rowcount != 1:
            raise HTTPException(409, "Disclosure request was decided by another officer; refresh the review queue.")
        audit(db, actor["sub"], "DISCLOSURE_" + body.decision, request_id, approved)
        db.commit()
    return {"request_id": request_id, "status": state, "approved_fields": sorted(approved), "data_classification": "SYNTHETIC"}


def add_synthetic_fir(fir_reference: str, station_code: str, registration_date: str,
                      occurrence_date: str | None = None):
    """Fixture helper for tests and isolated demos; never use real records."""
    if not DEMO:
        raise RuntimeError("Synthetic fixture insertion is disabled outside explicit demo mode.")
    with connect() as db:
        db.execute("""INSERT INTO fir_records VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
          (str(uuid.uuid4()), fir_reference, station_code, registration_date, occurrence_date,
           json.dumps(["SYNTHETIC-SECTION"]), "UNDER_INVESTIGATION", "UNKNOWN", "UNKNOWN", "UNKNOWN", "SYNTHETIC"))
        db.commit()


init_db()
