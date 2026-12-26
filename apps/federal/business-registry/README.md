# Federal business registry demonstrator

Standalone synthetic federal/provincial business-registry workflow. This is not an official SECP or provincial registrar service and does not issue legally valid registrations. Use fictional records only.

## Run and test

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.business_registry_main:app --reload
python -m pytest -q
```

## Isolated configuration

- `BUSINESS_REGISTRY_DATABASE_URL`: service-owned database URL (default local SQLite).
- `BUSINESS_REGISTRY_CREDENTIAL_PEPPER`: secret used to hash managed registrar credentials.
- `BUSINESS_REGISTRY_REGISTRAR_KEYS`: transitional static credential list; prefer managed credentials.
- `BUSINESS_REGISTRY_PROVISIONERS` or transitional `BUSINESS_REGISTRY_PROVISIONING_KEY`: credential administration authorization.
- `BUSINESS_REGISTRY_ADMIN_KEY`: transitional development-only shared registrar key.

The package contains its own Alembic history and runs migrations before the API starts. Do not use the transitional shared keys in production. Use a secret manager, unique named operators, managed registrar credentials, independent audit retention, database backups, and security review. The service must be independently governed and must not share a database or credentials with provincial services.


## Database and credential configuration

The container runs `alembic upgrade head` before Uvicorn. Alembic is the sole schema owner; the API does not create or silently repair tables at startup. The readiness endpoint executes a database query and returns HTTP 503 when the database cannot be reached.

For local Compose, copy `.env.example` to `.env`, generate a unique pepper, and configure at least one individually identified credential administrator in `BUSINESS_REGISTRY_PROVISIONERS` before issuing managed registrar keys. For example:

```bash
python -c 'import secrets; print(secrets.token_urlsafe(48))'
```

Set `BUSINESS_REGISTRY_CREDENTIAL_PEPPER` to the generated value and `BUSINESS_REGISTRY_PROVISIONERS` to a JSON array containing an `operator_id`, unique `api_key`, and `roles: ["CREDENTIAL_ADMIN"]`. Keep both values in a secret manager or local untracked `.env`; never commit them. The raw registrar key is returned once by the issue/rotate endpoint. The database stores only its keyed HMAC digest. An empty provisioner list disables managed credential administration. The shared provisioning and all-jurisdiction registrar keys are transitional development compatibility options, not production controls.

The service currently accepts synthetic applicant submissions without applicant authentication; `applicant_reference` and `submitted_by` are attribution strings, not verified identities. Do not treat this prototype intake as a secure public filing channel or submit real personal, financial, or commercially confidential information. Before real-world use, add an approved applicant identity and authorization model, rate limiting, evidence/document handling controls, retention and correction processes, and authority-approved statutory rules.
