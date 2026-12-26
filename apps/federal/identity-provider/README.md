# Federal synthetic identity provider

This is the independently buildable federal identity-provider application. It contains its own FastAPI package, SQLAlchemy model/schema/seed modules, X-Road provider description and client integration, dependency manifest, container build, and tests.

All records are fictional. This service is not affiliated with NADRA or any government department and must not receive real citizen data.

## Run locally

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

The service creates and seeds its own synthetic database. Configure `FEDERAL_IDENTITY_DATABASE_URL` to use a dedicated PostgreSQL database; the default is `./federal_identity_synthetic.db`.

## Test

```bash
python -m pytest -q
```

## Build

Run from this directory:

```bash
docker build -t federal-identity-provider:dev .
docker run --rm -p 8000:8000 -e FEDERAL_IDENTITY_DATABASE_URL=sqlite:///./federal_identity_synthetic.db federal-identity-provider:dev
```

X-Road consumer calls require the operator-configured `XROAD_CLIENT_ID`, `XROAD_NADRA_VERIFY_URL`, and optional `XROAD_CA_BUNDLE`. Configure a real trust domain, provider service description, certificates, and access rights separately; presence of environment settings alone does not establish connectivity or authorization.

## Ownership boundary

The federal department owns this service's source, database, release, secrets, container, and CI. Provincial systems must not import its internal Python modules or share its database. Interdepartmental exchange uses approved X-Road service contracts.
