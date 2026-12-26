# Sindh provincial directory service

This is the independently buildable Sindh provincial service. It owns its FastAPI implementation, SQLAlchemy data model, synthetic seed data, X-Road provider description, dependencies, container build, and tests.

All records are fictional. The service is not affiliated with the Government of Sindh and must not receive real citizen data.

## Run and test

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn app.sindh_main:app --reload --port 8200
python -m pytest -q
```

The database is controlled by `SINDH_DATABASE_URL`; the default is a local SQLite file. Set a department-owned PostgreSQL URL for deployment.

## Build

```bash
docker build -t sindh-directory:dev .
docker run --rm -p 8200:8000 -e SINDH_DATABASE_URL=sqlite:///./sindh_synthetic.db sindh-directory:dev
```

## Department boundary

Sindh owns its database, source, deployment, credentials, and release lifecycle. It does not import federal or other provincial application internals and does not share databases with them. Interdepartmental exchange is through approved versioned X-Road service contracts.
