# Provincial applications

Each provincial department owns its application directory and may release/deploy it without requiring a federal application release.

Every province must own its own API, data model, database, migrations, credentials, tests, deployment workflow, and service description. Provinces must not access one another's databases or import one another's application internals. Interoperability is through approved X-Road service contracts.

The existing provincial service implementations remain in `backend/app` during the compatibility phase. They will be moved province-by-province with their tests and deployment definitions; avoid creating a second source of truth before that cutover.
