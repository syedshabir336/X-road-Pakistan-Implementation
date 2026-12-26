# Federal applications

Federal application ownership boundary. Federal services are maintained and released independently of provincial services.

## Implemented standalone services

- `identity-provider/`: synthetic identity provider, provider service description, isolated database configuration, requirements, Dockerfile, tests, and its own GitHub Actions workflow. The legacy federal consumer routes are still present in the compatibility backend and are pending extraction.
- `business-registry/`: standalone synthetic national business-registry workflow, isolated `BUSINESS_REGISTRY_DATABASE_URL`, registrar credential management and audit model, X-Road service description, requirements, Dockerfile, tests, and its own GitHub Actions workflow.

## Planned service boundary

- `interoperability-consumer/`: separate federal consumer gateway and X-Road client configuration. Consumer routes currently coexist with the identity demonstrator in the compatibility backend and will be extracted after the federal API contract is stabilised.

The identity provider and business registry have standalone source trees. The legacy `backend/` implementation remains in place for current Compose deployments until the remaining migration and deployment cutover are complete.
