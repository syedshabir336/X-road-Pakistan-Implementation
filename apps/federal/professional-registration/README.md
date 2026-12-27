# National Professional Registration Services

This change introduces two independent, separately deployable national council services:

| Service | App path | Register categories |
|---|---|---|
| Pakistan Medical & Dental Council | `apps/federal/pmdc-registry/` | Medical practitioners and dental practitioners |
| Pakistan Engineering Council | `apps/federal/pec-registry/` | Registered Engineers (RE) and Professional Engineers (PE) |

Each app has its own FastAPI process, SQLite development database, API, Dockerfile and public portal. They do not share a practitioner database or issue one another's credentials.

## Architecture and governance\n\nSee [the federal hosting and independent council register architecture decision](ARCHITECTURE-DECISION.md). It is a proposed target model requiring formal government and council approval; it does not grant the federal operator authority over either statutory register.\n\n## Run independently

From each app directory:

```bash
pip install -r requirements.txt
export STAFF_TOKEN='local-development-only-secret'
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

For simultaneous local development, use separate ports and distinct local-only secrets, for example PM&DC on 8101 and PEC on 8102. Dockerfiles are provided in each app directory. Never deploy the shared-secret mechanism to production; see the architecture decision for the required identity and authorisation target.

## Workflows included

- Applicant intake with email-based application status lookup.
- Separate medical/dental and RE/PE application categories.
- Council-staff-only application queue and decision endpoint.
- Registration number creation only after an authorised staff approval.
- Public search and registration-number verification with limited public fields.
- Audit events for application submission, decisions and record creation.
- Health endpoints and OpenAPI docs.

## Nationwide register onboarding

These are new workflow services; they do not contain real doctors or engineers and do not automatically import existing registrations. A nationwide rollout must begin with the respective council's authoritative register export and a controlled migration plan: source ownership confirmation, field mapping, deduplication, qualification and status reconciliation, expiry and disciplinary-state reconciliation, signed import manifests, sample verification, exception handling, council sign-off and cutover. Do not scrape public names or invent registration numbers.

## Statutory and operating boundaries

- PM&DC retains sole authority for medical/dental qualification recognition, provisional/full/temporary registration, NRE/NEB and house-job requirements, licence validity, renewals and discipline. Implement final rules against the current PM&DC Act, regulations and council-issued instructions.
- PEC retains sole authority for accredited engineering qualification checks, RE/PE classification, EPE, experience, CPD, renewals and discipline. The initial PE intake applies the published five-year experience and EPE gate; council policy must govern final eligibility.
- Staff endpoints are disabled until `STAFF_TOKEN` is configured. This single-token mechanism is development-only. Production requires council identity federation, individual role-based access, MFA, separation of duties and immutable audit.
- No CNIC/passport values or document uploads are collected by these demonstrators. Production needs encrypted document storage, malware scanning, privacy controls and approved retention.
- Public search exposes only the minimum register fields. The council must approve the public disclosure schema and correction/appeal process.
- The generated registration numbers are demonstrator identifiers, not legal licences. Do not use these apps as statutory registers until the councils formally authorise deployment, data migration and cutover.

## Official reference material

- PM&DC: https://pmdc.pk/ and https://pmdc.pk/Documents/law/
- PEC: https://www.pec.org.pk/engineers-registration/
