# Balochistan provincial applications

Balochistan owns two distinct standalone service boundaries:

- **District directory:** `apps/provincial/balochistan/` root application, with its own `BALOCHISTAN_DATABASE_URL`, synthetic fixtures, X-Road OpenAPI descriptor, tests, Dockerfile, and CI workflow.
- **Local-government civil registration:** `civil-registration/` application, with a separate `BALOCHISTAN_CIVIL_DATABASE_URL`, authentication module, scoped user roles, X-Road caller allow-list, audit records, tests, Dockerfile, and independent CI workflow.

The directory provider is a citizen-led demonstration, not connected to Balochistan Government systems or official records. All directory fixtures are fictional and classified `SYNTHETIC`.

The civil-registration service is a synthetic-only birth, death, and marriage workflow demonstrator. It is not an official government service and does not issue legally valid certificates. It must never share runtime, database, credentials, or release lifecycle with the directory provider. Do not use it for real civil registration.

Both extracted services have their own source trees and independent checks. The legacy implementations remain in `backend/app` during the compatibility phase. The root Compose deployment has not yet been switched to these extracted services.


## Directorate of Schools Balochistan

The Directorate portal is maintained under `directorate-portal/` as a provincial school-administration interface. It is not a federal authority and does not own school-level student records. In this first pilot, the Directorate view is limited to government/public `SCHOOL` institutions registered in Balochistan. `PRIVATE_SCHOOL` is a distinct reserved institution type and is excluded from the Directorate and DEO routes; it has no active private-regulator portal until the competent provincial regulator and its legal delegation are confirmed.

The national synthetic education-registry API hosts the portal for this prototype, but hosting does not transfer record ownership or statutory authority. The Directorate receives province-scoped aggregate monitoring and delegated school-staff administration only. District Education Offices are represented separately by `DISTRICT_EDUCATION_OFFICE` institutions with a `BALOCHISTAN_DEO` role bound to one assigned district. DEO reads and staff provisioning are district-filtered. School registrars retain ownership of admissions, enrollment, attendance, progression and transfer records.

BBISE Quetta and BBTE are separate examination authorities, neither of which is a Directorate department. BBISE issues and verifies its own SSC/HSSC examination records; the synthetic education registry also models a limited BBTE issuer path for DAE/D.Com diplomas. IBCC attestation is a separate national authority workflow available only after issuer verification; technical-diploma attestation does not imply automatic equivalence. HEC degree attestation remains separate and does not replace university source-record verification.

## Digital stamp, affidavit and notary pilot

The independent `stamp-services/` application introduces a sandbox-first citizen workflow for stamp-paper requests, affidavit preparation and notary appointment requests. It keeps provincial treasury fee schedules unconfigured until an approved notification is supplied, refuses to claim a payment without an authenticated treasury receipt, and does not represent an appointment as a completed notarization. See [the pilot README](stamp-services/README.md) for deployment, API, security and legal integration requirements. It is not an official service and must not be used with real citizen data.
