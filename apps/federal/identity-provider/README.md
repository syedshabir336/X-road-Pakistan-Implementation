# Federal synthetic identity provider

This independently buildable service is the NADRA-style identity authority demonstrator for the government proof of concept. It owns its synthetic citizen database, centre enrolment workflow, identity issuance demonstration, and X-Road provider contract.

**Fictional data only.** This is an independent software proof of concept, not NADRA, not affiliated with any government entity, and not connected to official records. Do not enter real citizen data or use these workflows for legally valid identity enrolment.

## Centre enrolment workflow

Centre staff are provisioned through the local `NADRA_CENTRE_API_KEYS` environment variable. Its JSON object maps a demo bearer key to staff claims. Example for an isolated workstation:

```json
{
  "replace-with-a-long-random-demo-key": {
    "staff_id": "STAFF-SYN-CENTRE-01",
    "centre_id": "CENTRE-SYN-KHI-01",
    "roles": ["ENROLMENT_OFFICER"]
  },
  "replace-with-another-long-random-demo-key": {
    "staff_id": "STAFF-SYN-SUPERVISOR-01",
    "centre_id": "CENTRE-SYN-KHI-01",
    "roles": ["CENTRE_SUPERVISOR"]
  }
}
```

Never use the example values as credentials. Do not commit real keys. This environment-based mechanism is only a local PoC stand-in for managed staff identity, MFA, and central workforce access management.

Set `NADRA_CENTRE_API_KEYS` in the local `.env` file before starting Compose. The application deliberately disables centre operations with HTTP 503 when no staff keys are configured.

Submit a synthetic enrolment as an enrolment officer:

```http
POST /api/v1/centres/enrolments
Authorization: Bearer <officer-demo-key>
Content-Type: application/json
```

Requests must use a reserved fictional identifier in the `00000-0000000-0` pattern and fictional data. Applications are scoped to the submitting centre and start as `PENDING`.

A different centre supervisor reviews the application:

```http
POST /api/v1/centres/enrolments/{application_id}/decision
Authorization: Bearer <supervisor-demo-key>
Content-Type: application/json

{"decision":"APPROVE","reason":"Synthetic demonstration documents reviewed"}
```

Approval creates a stable synthetic `citizen_id` and an active synthetic citizen record. Rejection does not create an identity. A staff member cannot approve their own submission. Every submission and decision creates an audit event. Centre staff can list and retrieve only their centre's applications; audit history is restricted to supervisors and administrators.

## API

- `POST /api/v1/centres/enrolments` — submit centre enrolment.
- `GET /api/v1/centres/enrolments` — list this centre's applications; optional `status` filter.
- `GET /api/v1/centres/enrolments/{application_id}` — retrieve a centre-scoped application.
- `POST /api/v1/centres/enrolments/{application_id}/decision` — supervisor/admin approval or rejection.
- `GET /api/v1/centres/enrolments/{application_id}/audit` — supervisor/admin audit history.
- `POST /api/v1/identity/verify` — existing synthetic identity verification contract published through X-Road.

## Run locally

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
export NADRA_CENTRE_API_KEYS='{"demo-key":{"staff_id":"OFFICER-1","centre_id":"CENTRE-1","roles":["ENROLMENT_OFFICER"]},"demo-supervisor-key":{"staff_id":"SUPERVISOR-1","centre_id":"CENTRE-1","roles":["CENTRE_SUPERVISOR"]}}'
uvicorn app.main:app --reload --port 8000
```

The service creates its synthetic schema and seeds fictional records at startup. Configure `FEDERAL_IDENTITY_DATABASE_URL` to use a dedicated database; the default is a local SQLite file.

## Test

```bash
python -m pytest -q
```

The environment-key mechanism is not production authentication. Before any real deployment, replace it with managed workforce IAM, MFA, short-lived signed sessions, formal centre/staff provisioning and revocation, separation-of-duties controls, protected audit storage, privacy/legal review, and independent security testing. The next citizen self-service stage must add identity-holder authentication and proof-of-possession; a CNIC or synthetic identity reference alone must never grant access.
