# Punjab provincial directory service

Standalone FastAPI application for the Punjab synthetic district directory. This is an independent citizen-led proof of concept, not a Punjab Government system. All seeded records are fictional and classified `SYNTHETIC`; do not add real citizen data.

## Run locally

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn app.punjab_main:app --reload
```

Open `http://localhost:8000/docs`. The service exposes `/health`, `/health/ready`, `/api/v1/punjab/districts`, `/api/v1/punjab/districts/{district_code}`, and `/xroad/openapi.json`.

## Test

```bash
python -m pytest -q
```

## Database and container

Set `PUNJAB_DATABASE_URL` to a department-controlled database URL. The default is a local SQLite file, `punjab_synthetic.db`. For a container build:

```bash
docker build -t punjab-directory:local .
docker run --rm -p 8300:8000 -e PUNJAB_DATABASE_URL=sqlite:////data/punjab_synthetic.db punjab-directory:local
```

Mount a persistent, access-controlled volume at `/data` when using the container's SQLite configuration. Production deployment requires department-managed secrets, backups, migrations, monitoring, legal authority, and security review; this demo configuration is not production-ready.

## Ownership boundary

Punjab maintains this service, its database, release workflow, credentials, and X-Road service contract independently. Other departments must integrate through approved, versioned X-Road/API contracts rather than importing this application's internals or accessing its database.
