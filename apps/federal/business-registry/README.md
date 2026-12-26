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
