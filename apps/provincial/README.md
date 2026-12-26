# Provincial applications

Each provincial department owns its application directory and may release/deploy it without requiring a federal application release.

## Independent application status

- `sindh/`: standalone district-directory API, database configuration, X-Road service description, requirements, Dockerfile, tests, and department-specific CI. Tests and container build passed.
- `punjab/`: standalone synthetic district-directory API, database configuration, X-Road service description, requirements, Dockerfile, tests, and department-specific CI. Tests and container build passed.
- `khyber-pakhtunkhwa/`: standalone synthetic district-directory API, `KP_DATABASE_URL`, X-Road service description, requirements, Dockerfile, tests, and department-specific CI. Tests and container build passed.
- `balochistan/`: standalone synthetic district-directory API and separate `civil-registration/` application, each with its own database configuration, X-Road description, tests, Dockerfile, and independent CI workflow. Civil-registration standalone tests and Docker build passed.

Every province must own its own API, data model, database, migrations, credentials, tests, deployment workflow, and service description. Provinces must not access one another's databases or import one another's application internals. Interoperability is through approved X-Road service contracts.

Root Compose builds all provincial apps from their independent application directories. Balochistan civil registration has its own Alembic history, applied before startup. The legacy `backend/app` source remains temporarily for compatibility regression tests only; it is no longer the Compose build source.
