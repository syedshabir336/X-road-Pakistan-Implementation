# Provincial applications

Each provincial department owns its application directory and may release/deploy it without requiring a federal application release.

## Independent application status

- `sindh/`: standalone district-directory API, database configuration, X-Road service description, requirements, Dockerfile, tests, and department-specific CI workflow.
- `punjab/`: standalone synthetic district-directory API, database configuration, X-Road service description, requirements, Dockerfile, tests, and department-specific CI workflow.
- `khyber-pakhtunkhwa/`: ownership boundary scaffold; source and deployment migration pending.
- `balochistan/`: ownership boundary scaffold for separate directory and civil-registration services; source and deployment migration pending.

Every province must own its own API, data model, database, migrations, credentials, tests, deployment workflow, and service description. Provinces must not access one another's databases or import one another's application internals. Interoperability is through approved X-Road service contracts.

The existing implementations remain in `backend/app` during the compatibility phase. The extracted Sindh and Punjab services each have standalone build/test workflows. The root Docker Compose topology still uses the compatibility backend; service-by-service Compose cutover is pending, so the original demo remains runnable while the migration proceeds.
