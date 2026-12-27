# Federal applications

Federal services are maintained and released independently of provincial services.

## Standalone service boundaries

- `identity-provider/`: synthetic identity provider, provider service description, isolated database configuration, requirements, Dockerfile, tests, and its own GitHub Actions workflow.
- `interoperability-consumer/`: independent federal X-Road consumer gateway, outbound client configuration, provider-call tests, Dockerfile, and its own CI workflow. It owns no provider database.
- `business-registry/`: synthetic national business-registry workflow, isolated `BUSINESS_REGISTRY_DATABASE_URL`, registrar credential management and audit model, X-Road service description, requirements, Dockerfile, tests, and its own GitHub Actions workflow.
- `health-information-exchange/`: architecture-only boundary for a proposed federated national health-record and e-prescription exchange; not yet a runnable service. See `docs/national-health-information-exchange.md` for FHIR R4, consent, security, and rollout requirements.

Root Compose builds the federal identity provider, interoperability consumer, and business registry from these standalone directories. The legacy `backend/` copy remains only for compatibility regression tests and migration reference. CI and local Compose builds do not constitute production deployment.
