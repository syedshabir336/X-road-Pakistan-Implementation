# Khyber Pakhtunkhwa provincial directory service

Standalone FastAPI application for the KP synthetic district directory. This is an independent citizen-led proof of concept, not a KP Government system. Seeded records are fictional and classified `SYNTHETIC`; do not add real citizen data.

## Run locally

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn app.kp_main:app --reload
```

Open `http://localhost:8000/docs`. The service exposes `/health`, `/health/ready`, `/api/v1/kp/districts`, `/api/v1/kp/districts/{district_code}`, and `/xroad/openapi.json`.

## Test

```bash
python -m pytest -q
```

## Database and container

Set `KP_DATABASE_URL` to a department-controlled database URL. The default is local SQLite, `kp_synthetic.db`.

```bash
docker build -t kp-directory:local .
docker run --rm -p 8400:8000 -e KP_DATABASE_URL=sqlite:////data/kp_synthetic.db kp-directory:local
```

Mount a persistent, access-controlled volume at `/data` for container SQLite. Production requires department-managed secrets, backups, migrations, monitoring, legal authority, and security review; this demo is not production-ready.

## Ownership boundary

KP maintains this service, its database, release workflow, credentials, and X-Road service contract independently. Other departments integrate through approved, versioned contracts, not by importing this application's internals or accessing its database.
