# Legacy backend retirement audit

## Current decision

The `backend/` directory is not an active Compose build context and must not receive new features. It is **not yet safe to delete**: its compatibility test suite still exercises the former combined application, and its Alembic histories are retained as migration references.

This audit records the safe retirement sequence. It does not claim that production data has been migrated or that the local demonstration is connected to government systems.

## What has been extracted

The active application tree contains eight independently built services:

- Federal identity provider
- Federal interoperability consumer
- Federal business registry
- Sindh, Punjab, Khyber Pakhtunkhwa, and Balochistan directory providers
- Balochistan civil-registration service

Root Compose builds from these app directories. The department-boundary check rejects imports of `backend` modules from `apps/**/*.py`, legacy backend copy directives in app Dockerfiles, and a root Compose build from `./backend`.

The business-registry Alembic history (revisions `0001`–`0007`) is present under `apps/federal/business-registry/migrations/`. The Balochistan civil-registration history (revisions `0001`–`0003`) is present under `apps/provincial/balochistan/civil-registration/migrations/`. The first migration in each history was checked against its legacy counterpart during this audit and has matching schema operations. The extracted civil-registration app also has its own migration upgrade/downgrade test.

## What remains in the legacy tree

- `backend/tests/` and top-level `backend/test_*.py` contain regression coverage for the former combined API, provincial directory APIs, X-Road client behavior, civil-registration security/workflow behavior, and migration lifecycle.
- `backend/app/` is the former combined application source. It is not used as the build context for root Compose services.
- `backend/alembic.ini`, `backend/migrations/`, and `backend/business_registry_migrations/` are historical migration copies. Do not treat these as the migration authority for the extracted services.
- `backend/Dockerfile` and `backend/requirements.txt` support the legacy compatibility test environment only.

## Retirement gates

Do not delete `backend/` until every gate below is satisfied:

1. **Test ownership:** each still-useful assertion in the legacy suite is either represented by an app-owned test or explicitly marked obsolete with a reason. Tests that verify cross-service integration remain in an appropriate integration-test location.
2. **Migration ownership:** every retained revision is compared across the complete history, and the app-owned migration history is confirmed to be the sole maintained source. Any real database upgrade path must be documented and tested against a backup; never reset or recreate an existing database to make the extraction easier.
3. **Reference audit:** workflows, scripts, documentation, Compose files, Dockerfiles, and developer commands no longer depend on `backend/` except for an intentionally temporary compatibility job.
4. **CI replacement:** app-owned and integration workflows pass without importing the legacy application. A deliberate compatibility-retirement change should remove the old workflow only after replacement coverage is green.
5. **Data safety:** database ownership, backup/restore, migration rollback limits, and retention obligations are documented before removing any migration or operational artifact.

## Safe operating rules while gates remain open

- Add new features and fixes only in the owning `apps/<domain>/` service.
- Keep the legacy compatibility workflow isolated from app build and release workflows.
- Do not publish the legacy backend image or use it for deployment.
- Do not delete or rewrite migration revisions to make histories look identical.
- Treat all current records and identifiers as synthetic demonstration data.

## Next technical step

Create a test-by-test parity inventory between the legacy suite and the eight app-owned suites, then move only genuinely unique cross-service tests into a dedicated integration-test location. In a separate change, compare the full Alembic revision graphs and generated schemas. Only after those reviews should the legacy source tree be removed.
