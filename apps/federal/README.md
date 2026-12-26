# Federal applications

Federal services are maintained and released independently of provincial services.

## Standalone service boundaries

- `identity-provider/`: synthetic identity provider, provider service description, isolated database configuration, requirements, Dockerfile, tests, and its own GitHub Actions workflow.
- `interoperability-consumer/`: independent federal X-Road consumer gateway, outbound client configuration, provider-call tests, Dockerfile, and its own CI workflow. It owns no provider database.
- `business-registry/`: synthetic national business-registry workflow, isolated `BUSINESS_REGISTRY_DATABASE_URL`, registrar credential management and audit model, X-Road service description, requirements, Dockerfile, tests, and its own GitHub Actions workflow.

The compatibility `backend/` still contains the original combined routes until Compose and deployment cutover is completed. The extracted applications are separate source packages; their standalone CI checks do not by themselves mean the root Compose topology has switched to them.
