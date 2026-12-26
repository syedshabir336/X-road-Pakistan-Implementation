# Balochistan synthetic civil-registration demonstrator

This is a standalone, synthetic-only birth, death, and marriage workflow demonstrator. It is not an official government service and does not issue legally valid certificates. Never enter real citizen or civil-registration data.

## Run and test

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
export BALOCHISTAN_CIVIL_AUTH_SECRET='replace-with-at-least-32-random-bytes-for-local-testing'
alembic upgrade head
uvicorn app.balochistan_civil_main:app --reload
python -m pytest -q
```

## Isolated configuration

- `BALOCHISTAN_CIVIL_DATABASE_URL`: dedicated database URL (default local SQLite file).
- `BALOCHISTAN_CIVIL_AUTH_SECRET`: required, at least 32 bytes; use a secret manager outside local tests.
- `BALOCHISTAN_CIVIL_BOOTSTRAP_USERS`: optional JSON object of initial demo users with pre-hashed credentials.
- `BALOCHISTAN_CIVIL_REQUIRE_XROAD_CLIENT` and `BALOCHISTAN_CIVIL_XROAD_ALLOWED_CLIENTS`: caller allow-list policy.

Build with `docker build -t balochistan-civil:local .`. The image contains the independent Alembic history; startup runs `alembic upgrade head` before Uvicorn. The service must retain its own database, credentials, audit trail, security policy, image, and deployment lifecycle, separate from the provincial directory provider.

This demonstrator requires independent security, privacy, legal, operational, and data-governance review before any non-synthetic use. It must not be used to register real births, deaths, or marriages.
