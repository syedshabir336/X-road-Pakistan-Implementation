# Balochistan civil registry database development

The Balochistan civil-registration demonstrator owns a separate database and Alembic migration history. Its tables are not created by application startup.

## Apply migrations locally

Run these commands from the `backend` directory:

```bash
python -m pip install -r requirements.txt
export BALOCHISTAN_CIVIL_DATABASE_URL=sqlite:///./balochistan_civil_synthetic.db
alembic upgrade head
uvicorn app.balochistan_civil_main:app --reload --port 8600
```

For Docker Compose, the `balochistan-civil-api` service runs `alembic upgrade head` before starting Uvicorn. The database file remains on the named `balochistan-civil-data` volume.

## Inspect and change the schema

```bash
alembic current
alembic history
alembic revision --autogenerate -m "describe schema change"
alembic upgrade head
```

Review every generated migration before committing it. In particular, verify foreign keys, indexes, server defaults, nullability, and any data backfill. Do not edit a migration that has already been applied to a shared database; create a new revision instead.

To roll back one revision during local development:

```bash
alembic downgrade -1
```

A downgrade can destroy data. Back up any database that matters before applying schema changes. These commands and the included sample data are for synthetic development only.

## Tests

Run the civil API and migration tests from `backend`:

```bash
python -m pytest test_balochistan_civil_api.py test_balochistan_civil_migrations.py
```

The migration test creates a temporary SQLite database, applies the initial revision, checks the expected tables, and downgrades it. It does not connect to a government system or use real personal information.
