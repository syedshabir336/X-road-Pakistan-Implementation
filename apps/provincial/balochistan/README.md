# Balochistan provincial applications

Balochistan owns two distinct standalone service boundaries:

- **District directory:** `apps/provincial/balochistan/` root application, with its own `BALOCHISTAN_DATABASE_URL`, synthetic fixtures, X-Road OpenAPI descriptor, tests, Dockerfile, and CI workflow.
- **Local-government civil registration:** `civil-registration/` application, with a separate `BALOCHISTAN_CIVIL_DATABASE_URL`, authentication module, scoped user roles, X-Road caller allow-list, audit records, tests, Dockerfile, and independent CI workflow.

The directory provider is a citizen-led demonstration, not connected to Balochistan Government systems or official records. All directory fixtures are fictional and classified `SYNTHETIC`.

The civil-registration service is a synthetic-only birth, death, and marriage workflow demonstrator. It is not an official government service and does not issue legally valid certificates. It must never share runtime, database, credentials, or release lifecycle with the directory provider. Do not use it for real civil registration.

Both extracted services have their own source trees and independent checks. The legacy implementations remain in `backend/app` during the compatibility phase. The root Compose deployment has not yet been switched to these extracted services.
