# Federal applications

Federal services are maintained and released independently of provincial services.

## Standalone service boundaries

- `identity-provider/`: synthetic identity provider, provider service description, isolated database configuration, requirements, Dockerfile, tests, and its own GitHub Actions workflow.
- `interoperability-consumer/`: independent federal X-Road consumer gateway, outbound client configuration, provider-call tests, Dockerfile, and its own CI workflow. It owns no provider database.
- `business-registry/`: synthetic national business-registry workflow, isolated `BUSINESS_REGISTRY_DATABASE_URL`, registrar credential management and audit model, X-Road service description, requirements, Dockerfile, tests, and its own GitHub Actions workflow.
- `health-information-exchange/`: runnable synthetic federated health-record and e-prescription sandbox with separate provider/exchange stores, consent, patient/clinician access, pharmacy demo workflow, tests, and CI. It is not a production clinical service; see its README and [the architecture specification](../../docs/national-health-information-exchange.md).
- `national-patient-portal/`: responsive patient-facing frontend for the synthetic NHI/HIE APIs, including identity profile, clinical timeline, consent revocation and access history. It is a browser client, not an identity provider; see its README for demo authentication and security limitations.

Root Compose builds the federal identity provider, interoperability consumer, business registry, synthetic health-exchange sandbox, and patient portal from their standalone directories. The portal is available at http://localhost:8088 when the local stack is running. The legacy `backend/` copy remains only for compatibility regression tests and migration reference. CI and local Compose builds do not constitute production deployment.
- `national-jobs-portal/`: standalone frontend for the synthetic federal National Jobs Portal. The education-registry API currently hosts its `/api/v1/national-jobs` backend and serves this frontend at `/national-jobs/`; see the education-registry README for the API contract and integration limitations.
