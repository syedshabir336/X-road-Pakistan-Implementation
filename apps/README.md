# Department-owned applications

This directory is the boundary for independently maintained and deployed government-domain applications.

- `federal/`: federal services and federal consumer integrations.
- `provincial/`: independently operated provincial applications, one directory per province.

Each application must own its runtime entry point, dependency lock/requirements, environment contract, database migrations, tests, container build, deployment workflow, and operational documentation. No application may import another department's internal modules or share its database. Cross-department exchange is through versioned API contracts and X-Road service interfaces.

Shared protocol code belongs in a separately versioned `packages/` library; it must not contain department-specific business rules or data models.

During migration, the existing `backend/` tree remains the compatibility source of truth. Do not independently edit duplicated application code until a service has been moved and its CI/deployment path switched in the same change. This avoids two competing implementations.
