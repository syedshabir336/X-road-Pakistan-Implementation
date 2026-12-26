# Provincial applications

Each provincial department owns its application directory and may release/deploy it without requiring a federal application release.

## Independent application status

- `sindh/`: standalone district-directory API, database configuration, X-Road service description, requirements, Dockerfile, tests, and department-specific CI. Tests and container build passed.
- `punjab/`: standalone synthetic district-directory API, database configuration, X-Road service description, requirements, Dockerfile, tests, and department-specific CI. Tests and container build passed.
- `khyber-pakhtunkhwa/`: standalone synthetic district-directory API, `KP_DATABASE_URL`, X-Road service description, requirements, Dockerfile, tests, and department-specific CI. Tests and container build passed.
- `balochistan/`: standalone synthetic district-directory API and separate `civil-registration/` application, each with its own database configuration, X-Road description, tests, Dockerfile, and independent CI workflow. Civil-registration CI validation is in progress.

Every province must own its own API, data model, database, migrations, credentials, tests, deployment workflow, and service description. Provinces must not access one another's databases or import one another's application internals. Interoperability is through approved X-Road service contracts.

The provincial directory providers and Balochistan civil-registration service are now built by root Compose from their independent application directories. Civil registration has its own Alembic history and Compose runs its migrations before startup. The legacy `backend/app` source remains during the staged compatibility phase.
