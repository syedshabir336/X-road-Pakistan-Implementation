# Balochistan provincial applications

Balochistan owns two distinct service boundaries:

- **District directory:** standalone FastAPI application in `app/`, with its own `BALOCHISTAN_DATABASE_URL`, synthetic fixtures, X-Road OpenAPI descriptor, tests, Dockerfile, and CI workflow.
- **Local-government civil registration:** separate application boundary, database, migration history, credentials, API access policy, tests, container image, and deployment lifecycle. Its source extraction is pending.

The directory provider is a citizen-led demonstration, not connected to Balochistan Government systems or official records. All directory fixtures are fictional and classified `SYNTHETIC`.

The civil-registration service handles substantially more sensitive workflows. It must never share its runtime, database, credentials, or release lifecycle with the directory provider. It must remain a synthetic-only demonstrator and must not be represented as issuing legally valid certificates.

The legacy implementations remain in `backend/app` during the compatibility phase. The root Compose deployment has not yet been switched to the extracted directory service.
