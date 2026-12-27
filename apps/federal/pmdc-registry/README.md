# PM&DC National Medical and Dental Practitioner Register

Independent FastAPI service and SQLite store. This application is designed for nationwide operation by its statutory council, not as a shared cross-council database.

## Run locally

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
export STAFF_TOKEN='set-a-long-random-secret'
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Open `/`; API docs at `/docs`; health at `/health`.

## API
- `POST /api/v1/applications` — public application intake.
- `GET /api/v1/applications/{application_id}?email=...` — applicant status.
- `GET /api/v1/staff/applications?status=SUBMITTED&category=...&limit=50&offset=0` — council staff queue; `X-Council-Token` required. `limit` is bounded to 1–100; `offset` is zero-based; response includes `total`, `limit` and `offset` for page navigation.
- `POST /api/v1/staff/applications/{application_id}/decision` — council decision; `X-Council-Token` required.
- `GET /api/v1/register?q=...` — public, minimal active register search.
- `GET /api/v1/register/verify/{registration_no}` — public number verification.
- `POST /api/v1/staff/register/{registration_no}/status?status=SUSPENDED|ACTIVE|CANCELLED` — council-authorised lifecycle status change; reason required.
- `POST /api/v1/staff/register/{registration_no}/renew` — update future validity date for an active record; reason required.
- `GET /api/v1/staff/register/{registration_no}/audit` — council-only application and register audit history.

## Production requirements
This is an intake and workflow demonstrator, not an official council register. No registration number is issued until a council staff account approves the application. Production must use council-controlled identity and RBAC/MFA, encrypted managed database and document storage, malware scanning, audit retention, payment integration approved by the council, verified institution/qualification data, legally approved data-sharing and public-register fields, security assessment, disaster recovery and council-authorised migration/cutover. Do not import or publish synthetic people as real practitioners. Do not accept CNIC, passport numbers or document uploads through this demo.

### Council review workflow (development)

- `GET /api/v1/staff/applications?status=SUBMITTED&category=...` filters the staff queue.
- `POST /api/v1/staff/applications/{application_id}/review-notes` records a structured evidence/identity/qualification review outcome and optional evidence reference.
- `GET /api/v1/staff/applications/{application_id}/audit` returns the application audit trail, including review notes.
- Review notes do not change application status or issue a registration; final decisions remain a separate council action.

These endpoints currently share the local-development `STAFF_TOKEN` gate. The actor labels are audit metadata, **not authenticated role separation**. Production deployment requires council-approved identity, MFA, role/delegation enforcement and separation of duties.
