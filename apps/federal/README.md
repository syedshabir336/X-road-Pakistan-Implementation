# Federal applications

Federal application ownership boundary. Federal services are maintained and released independently of provincial services.

## Implemented standalone service

- `identity-provider/`: synthetic identity provider, federal X-Road consumer routes, provider service description, isolated database configuration, requirements, Dockerfile, tests, and its own GitHub Actions workflow.

## Planned service boundaries

- `interoperability-consumer/`: separate federal consumer gateway and X-Road client configuration. Consumer routes currently coexist with the identity demonstrator and will be extracted after the federal API contract is stabilised.
- `business-registry/`: national business-registry demonstrator, with its own database and migrations. It remains in the compatibility backend until its independent migration is complete.

The federal identity service is buildable and testable from its own directory. The legacy `backend/` implementation remains in place for current Compose deployments until the remaining migration and deployment cutover are complete.
