# Department-owned applications

This directory contains independently designed applications for a future Pakistan X-Road implementation. It is not an integration layer for existing government frameworks.

- `federal/`: federal services and federal consumer integrations, including the non-operational `federal/pakistan-code/` legislative information platform prototype.
- `provincial/`: independently operated provincial applications, one directory per province.

Each application owns its runtime entry point, dependencies, environment contract, database, migrations, tests, container build, deployment workflow, and operational documentation. No application may import another domain's internal modules or share its database. No existing national framework or external government platform may be treated as a runtime dependency. Future cross-domain exchange is through independently specified, versioned API contracts carried over X-Road.

Shared protocol code belongs in a separately versioned `packages/` library; it must not contain department-specific business rules or data models.

The Pakistan Code prototype is a public catalogue UI with fictional records only. It has no legal text ingestion, API, database or official source connection. See [Pakistan Code README](federal/pakistan-code/README.md) and its [CLML licensing and Pakistan profile](federal/pakistan-code/docs/clml-licensing-and-pakistan-profile.md).

The extracted `apps/` directories are the active source for root Compose services. See the [legacy backend retirement audit](../docs/legacy-backend-retirement.md) for the remaining compatibility suite, migration references, and required deletion gates. The legacy `backend/` tree is retained temporarily for compatibility regression tests and migration reference; it is not the build context for deployed Compose services. Do not add new features to the legacy copy. Retire it only after compatibility tests and migration assets have been deliberately relocated or replaced.

## Independent image publishing

Each department can publish only its selected application image through [Publish department app image](../.github/workflows/publish-department-app-image.yml). Run the workflow manually on `main`, select one app, and provide a tag. It publishes that app to GitHub Container Registry (`ghcr.io`) with both the requested tag and an immutable commit-SHA tag. The workflow does not deploy to a runtime environment. Configure package visibility and consumer access in GitHub Packages before distributing images; production deployment still requires an approved hosting environment, secrets, approvals, and operational controls.
