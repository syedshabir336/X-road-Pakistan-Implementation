# Islamabad Police API foundation

Agency-local FastAPI service for the citizen and officer portal prototypes. This is an implementation foundation, not an approved government service.

## Security boundary

- OIDC RS256 access-token validation is mandatory for all complaint endpoints. Configure `ISLAMABAD_POLICE_OIDC_ISSUER`, `ISLAMABAD_POLICE_OIDC_AUDIENCE`, and `ISLAMABAD_POLICE_OIDC_JWKS_URL` from the approved identity provider. No header-based, password, static-token, or synthetic identity fallback exists.
- Tokens must contain `agency=ISLAMABAD_POLICE`; citizens need `CITIZEN`; staff need `OFFICER`, `SUPERVISOR`, or `UNIT_ADMIN` and an `org_units` claim.
- Citizen list queries are bound to the verified `sub`. Staff detail and queue queries enforce server-side organisational-unit scope. The browser never supplies the authoritative identity.
- Audit events record submission and status changes. They are not yet tamper-evident or exported to independently administered retention; this is a production release blocker.
- The API does not register FIRs, make legal determinations, perform person-wide search, or integrate with X-Road. X-Road adapters must be separately approved and must not bypass this agency API's authorisation boundary.

## Local run

```bash
cd apps/agencies/islamabad-police/api
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
export ISLAMABAD_POLICE_OIDC_ISSUER='https://<approved-issuer>'
export ISLAMABAD_POLICE_OIDC_JWKS_URL='https://<approved-issuer>/.well-known/jwks.json'
export ISLAMABAD_POLICE_OIDC_AUDIENCE='islamabad-police-api'
export ISLAMABAD_POLICE_DATABASE_URL='postgresql+psycopg://<user>:<password>@<host>:5432/<database>'
uvicorn app.main:app --reload
```

The default SQLite URL is for isolated local development only. `APP_ENV=production` rejects SQLite. Schema creation is migration-managed; this initial increment intentionally does not auto-create production tables. Configure the database schema through the agency's approved migration process before starting the API.

## Initial routes

- `POST /api/v1/citizen/complaints` — submit a complaint; subject comes from verified OIDC `sub`.
- `GET /api/v1/citizen/complaints` — list only the caller's complaints.
- `GET /api/v1/staff/complaints?unit=<authorised-unit>` — staff queue restricted to token organisational units.
- `GET /api/v1/staff/complaints/{complaint_id}` — object-level scope check.
- `PATCH /api/v1/staff/complaints/{complaint_id}/status` — controlled administrative workflow with event record.

The API currently has no assignment endpoint, evidence upload, notification delivery, citizen identity proofing, production migrations, or external agency/X-Road integration. Do not submit real personal information or case material until legal authority, privacy assessment, security testing, agency governance, database migration, backup/retention and operational approval are complete.
