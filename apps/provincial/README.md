# Provincial applications

Each provincial department owns its application directory and may release/deploy it without requiring a federal application release.

## Independent application status

- `sindh/`: standalone district-directory API, database configuration, X-Road service description, requirements, Dockerfile, tests, and department-specific CI workflow.
- `punjab/`: ownership boundary scaffold; source and deployment migration pending.
- `khyber-pakhtunkhwa/`: ownership boundary scaffold; source and deployment migration pending.
- `balochistan/`: ownership boundary scaffold for separate directory and civil-registration services; source and deployment migration pending.

Every province must own its own API, data model, database, migrations, credentials, tests, deployment workflow, and service description. Provinces must not access one another's databases or import one another's application internals. Interoperability is through approved X-Road service contracts.

The existing implementations remain in `backend/app` during the compatibility phase. Sindh's extracted service is independently buildable; remaining provincial source moves and Compose cutovers will be performed province-by-province with their tests.
