# Islamabad Police API foundation

Agency-local FastAPI service for the citizen and officer portal prototypes. This is an implementation foundation, not an approved government service.

## Security boundary

- OIDC RS256 access-token validation is mandatory for all complaint endpoints. Configure `ISLAMABAD_POLICE_OIDC_ISSUER`, `ISLAMABAD_POLICE_OIDC_AUDIENCE`, and `ISLAMABAD_POLICE_OIDC_JWKS_URL` from the approved identity provider. No header-based, password, static-token, or synthetic identity fallback exists.
- Tokens must contain `agency=ISLAMABAD_POLICE`; citizens need `CITIZEN`; staff need `OFFICER`, `SUPERVISOR`, or `UNIT_ADMIN` and an `org_units` claim. The unassigned intake queue additionally requires the explicit signed boolean claim `agency_intake=true` on a `UNIT_ADMIN` token; local unit membership alone never grants agency-wide intake access.
- Citizen list queries are bound to the verified subject. Staff detail, queue, assignment and status operations enforce server-side organisational-unit scope. Only a supervisor or unit administrator may assign a complaint, and only to a unit in their signed token scope.
- Audit events record submission, assignment and status changes. They are not yet tamper-evident or exported to independently administered retention; this is a production release blocker.
- The API does not register FIRs, make legal determinations, perform person-wide search, or integrate with X-Road. X-Road adapters must be separately approved and must not bypass this agency API's authorisation boundary.

## Request correlation and logging

Every request receives a server-generated UUID in the `X-Request-ID` response header. The API emits one structured JSON access-log event with the request ID, HTTP method, route template, status code and elapsed time. Caller-supplied request IDs are not trusted. Query strings, headers, tokens, identity claims and request/response bodies are deliberately excluded. Route templates are logged instead of raw paths to avoid recording opaque complaint identifiers. Configure the hosting platform to retain and restrict these logs under the agency-approved operational policy; this is not a substitute for tamper-evident business audit records.

## Safe submission retries

Citizen complaint submission accepts an optional `Idempotency-Key` header (16–128 ASCII letters, digits, dot, underscore, tilde or hyphen). The key is scoped to the verified citizen subject and stored only as a SHA-256 hash; the normalized request body is also hashed. Repeating the same key and same request returns the original complaint instead of creating a duplicate. Reusing a key with a different request returns HTTP 409. Requests without the header retain the original one-shot behavior. The database uniqueness constraint handles concurrent retries. Idempotency records require an agency-approved retention/expiry policy before production use; automatic expiry is not yet implemented.

## Health checks

- `GET /health/live` is a process-only liveness probe and does not require the database.
- `GET /health/ready` executes a minimal database check and returns `503` with a generic message if the database is unavailable. It does not expose connection details.
- `GET /health` remains as a backwards-compatible liveness response.

Use readiness for traffic admission and liveness for process supervision. These endpoints do not certify external identity-provider, X-Road, notification or other downstream integrations.

## Automated security tests

`python -m pytest -q` includes complaint idempotency replay/conflict/citizen-scope/key-validation/hashed-storage tests and signed RS256 token tests using an ephemeral test keypair. The suite verifies a valid token and rejects tampered signatures, expired tokens, wrong issuer/audience, wrong agency, malformed identity/scope claims and unconfigured OIDC. The JWKS lookup is stubbed in these unit tests; deployment against the agency-approved identity provider and its live JWKS endpoint remains a separate integration/security acceptance step.

## Local run

```bash
cd apps/agencies/islamabad-police/api
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
export ISLAMABAD_POLICE_OIDC_ISSUER='https://<approved-issuer>'
export ISLAMABAD_POLICE_OIDC_JWKS_URL='https://<approved-issuer>/.well-known/jwks.json'
export ISLAMABAD_POLICE_OIDC_AUDIENCE='islamabad-police-api'
export ISLAMABAD_POLICE_DATABASE_URL='postgresql+psycopg://<user>:<password>@<host>:5432/<database>'
alembic -c alembic.ini upgrade head
uvicorn app.main:app --reload
```

The default SQLite URL is for isolated local development only. `APP_ENV=production` rejects SQLite. Migrations are explicit and are not automatically run by the API container. Run the approved migration job before deploying a new version.

## Initial routes

- `POST /api/v1/citizen/complaints` — submit a complaint; subject comes from verified OIDC `sub`.
- `GET /api/v1/citizen/services` — public service catalogue.
- `GET /api/v1/citizen/complaints` — list only the caller's complaints.
- `GET /api/v1/citizen/complaints/{complaint_id}` — retrieve an owned complaint.
- `GET /api/v1/citizen/complaints/{complaint_id}/timeline` — citizen-safe events only; excludes staff identities, unit names and internal notes.
- `GET /api/v1/staff/intake` — unassigned items for explicitly authorised agency intake administrators only.
- `GET /api/v1/staff/complaints?unit=<authorised-unit>` — staff queue restricted to token organisational units.
- `GET /api/v1/staff/complaints/{complaint_id}` — object-level scope check.
- `POST /api/v1/staff/complaints/{complaint_id}/assignment` — supervisor/unit-admin assignment within their signed unit scope.
- `PATCH /api/v1/staff/complaints/{complaint_id}/status` — controlled administrative workflow with event record.

No evidence upload, notification delivery, citizen identity proofing, tamper-evident audit storage, independent migration review, or external agency/X-Road integration is included. Do not submit real personal information or case material until legal authority, privacy assessment, security testing, agency governance, backup/retention and operational approval are complete.
