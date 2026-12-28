# Federal business registry demonstrator

Standalone synthetic federal/provincial business-registry workflow. This is not an official SECP or provincial registrar service and does not issue legally valid registrations. Use fictional records only.

## Run and test

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.business_registry_main:app --reload
python -m pytest -q
```

## Isolated configuration

- `BUSINESS_REGISTRY_DATABASE_URL`: service-owned database URL (default local SQLite).
- `BUSINESS_REGISTRY_CREDENTIAL_PEPPER`: secret used to hash managed registrar credentials.
- `BUSINESS_REGISTRY_REGISTRAR_KEYS`: transitional static credential list; prefer managed credentials.
- `BUSINESS_REGISTRY_PROVISIONERS` or transitional `BUSINESS_REGISTRY_PROVISIONING_KEY`: credential administration authorization.
- `BUSINESS_REGISTRY_ADMIN_KEY`: transitional development-only shared registrar key.

The package contains its own Alembic history and runs migrations before the API starts. Do not use the transitional shared keys in production. Use a secret manager, unique named operators, managed registrar credentials, independent audit retention, database backups, and security review. The service must be independently governed and must not share a database or credentials with provincial services.


## Database and credential configuration

The container runs `alembic upgrade head` before Uvicorn. Alembic is the sole schema owner; the API does not create or silently repair tables at startup. The readiness endpoint executes a database query and returns HTTP 503 when the database cannot be reached.

For local Compose, copy `.env.example` to `.env`, generate a unique pepper, and configure at least one individually identified credential administrator in `BUSINESS_REGISTRY_PROVISIONERS` before issuing managed registrar keys. For example:

```bash
python -c 'import secrets; print(secrets.token_urlsafe(48))'
```

Set `BUSINESS_REGISTRY_CREDENTIAL_PEPPER` to the generated value and `BUSINESS_REGISTRY_PROVISIONERS` to a JSON array containing an `operator_id`, unique `api_key`, and `roles: ["CREDENTIAL_ADMIN"]`. Keep both values in a secret manager or local untracked `.env`; never commit them. The raw registrar key is returned once by the issue/rotate endpoint. The database stores only its keyed HMAC digest. An empty provisioner list disables managed credential administration. The shared provisioning and all-jurisdiction registrar keys are transitional development compatibility options, not production controls.

Applicant write operations (name reservation, submission, statutory filings, and ownership changes) require an authenticated applicant when `OIDC_REQUIRED=true`. The applicant role must be `CITIZEN` or `BUSINESS_APPLICANT`; the server derives the applicant reference from the verified token subject and checks ownership on subsequent writes. Client-supplied `applicant_reference` and `submitted_by` values are not trusted in OIDC mode.

When OIDC is disabled, applicant write operations fail closed by default. For isolated, loopback-only synthetic development and automated tests, an operator may explicitly set `BUSINESS_REGISTRY_ALLOW_UNAUTHENTICATED_DEMO=true`. This bypass has no identity or ownership assurance and must never be enabled in a shared, internet-facing, staging, or production environment. The demo intake is not a secure public filing channel. Real-world use still requires authority-approved identity proofing, rate limiting, evidence/document controls, retention/correction processes, statutory rules, and independent security review.


## Applicant self-service API

With `OIDC_REQUIRED=true`, an authenticated `CITIZEN` or `BUSINESS_APPLICANT` can use the applicant dashboard endpoints. The applicant reference is derived from the verified OIDC subject; clients do not need to send or choose an applicant reference.

- `GET /api/v1/business-registry/my/businesses?limit=20&offset=0` — list only the caller's business applications and registrations.
- `GET /api/v1/business-registry/my/businesses/{business_id}` — retrieve one owned business and its current status.
- `GET /api/v1/business-registry/my/businesses/{business_id}/filings` — view statutory filing history and decisions.
- `GET /api/v1/business-registry/my/businesses/{business_id}/ownership-changes` — view ownership-change requests and decisions.

The dashboard endpoints deliberately reject anonymous demo mode. Requests for another applicant's business return the same 404 response as a missing record. Pagination is bounded to 100 records per request.


## National portal architecture and jurisdiction policy

The target programme is a project-owned national Business Registration Portal and workflow platform, not a portal aggregator. The architecture decision, including statutory-authority boundaries, legacy migration/cutover, national index, and X-Road role, is documented in `docs/national-business-registration-architecture.md`.

The jurisdiction catalogue is exposed at `GET /api/v1/business-registry/jurisdictions` and is also listed in the X-Road OpenAPI contract. It is policy metadata only; it does not confer registrar authority or establish a live government connection.

The initial Balochistan partnership-firm entry records the Registrar of Firms, Partnership Act sections 57–59, the 2022 section 59 amendment, section 58 application particulars, and the 48-hour statutory wording. The 48-hour clock is deliberately disabled pending legal confirmation of the qualifying receipt event, incomplete-application treatment, calendar/working-hour computation, holidays, and pause rules. Do not treat this catalogue as production legal advice or enable statutory timers without approval from the competent authority.

All current records and workflows remain synthetic. No legacy portal data is migrated and no government service is connected by this change.


## Balochistan partnership application workflow (synthetic)

The Balochistan pilot exposes an applicant draft/submit flow and a province-scoped Registrar queue under `/api/v1/business-registry/balochistan/partnership-applications`.

- Captures section 58 particulars: firm name, principal and additional business places, partner names/addresses/joining dates, firm duration, signatures or authorised-agent particulars, and prescribed verification.
- Evidence entries are metadata references (category, filename, media type, SHA-256 digest, and storage reference). This increment does not upload or store document binaries.
- Applicant drafts are private to the authenticated applicant subject. The explicit local synthetic demo mode uses a shared synthetic identity and is not suitable for deployment.
- Registrar queue/review/correction/final-decision operations require a Balochistan provincial Registrar scope. A final registration requires the Registrar role, a reasoned note, and the official registration number supplied by the Registrar.
- Workflow events are append-only. The platform records the actor and decision timestamp; it does not generate a statutory registration number or make the legal decision.
- No 48-hour clock is started. The statutory clock remains disabled pending competent-authority confirmation of its trigger and computation rules.

Use synthetic names, addresses, identity references, and evidence only. Never submit real CNICs or confidential records to this demonstrator.


The applicant may update a `DRAFT` or `CORRECTION_REQUESTED` application using `PUT /api/v1/business-registry/balochistan/partnership-applications/mine/{application_id}`. The update returns it to `DRAFT`; the applicant must explicitly submit it again.


## Balochistan applicant portal (pilot UI)

A minimal applicant-facing HTML interface is served at:

`GET /api/v1/business-registry/balochistan/partnership-applications/portal`

The page supports OIDC bearer-token authenticated applicant sessions, loading only the caller's own applications, creating drafts, editing drafts or correction-requested applications, and submitting them to the Registrar. The token remains in page memory and is not written to browser storage. This is a developer/pilot shell, not a production sign-in experience: production deployment must integrate the authority-approved OIDC authorization-code flow and session lifecycle rather than asking end users to paste tokens.

The form deliberately accepts fictional data only. Evidence metadata may be referenced but there is no binary upload, malware scanning, document quarantine, retention enforcement, or object-storage integration in this increment. Do not deploy for public filings until those controls, approved identity proofing, accessibility/security review, and competent-authority approval are complete.


## Balochistan Registrar operations portal (pilot UI)

A minimal authority workspace is served at:

`GET /api/v1/business-registry/balochistan/partnership-applications/registrar-portal`

The workspace lists the Registrar queue by workflow state, opens an application record, starts review, records a reasoned correction request, and submits a Registrar-attributed register/reject decision. It uses the existing API routes; server-side OIDC role and Balochistan authority-scope checks remain the security boundary. The page token is held in memory only. The UI route itself is public static content and grants no API access.

This remains a synthetic pilot shell, not a production Registrar login or case-management deployment. Use fictional records only. The competent Registrar alone makes statutory decisions and supplies any official registration number. Production requires authority-approved OIDC sign-in, MFA and session controls, audited role provisioning, security/accessibility testing, operational approval, and document intake/storage controls.


## Production security baseline and evidence-intake design

See `docs/business-registry-production-security-baseline.md` for the staged controls and acceptance gates covering identity, authority provisioning, evidence upload, malware quarantine, retention, audit integrity, operations, and launch approval. This is a requirements baseline, not a claim that these production controls have been implemented. The current partnership workflow still accepts evidence metadata only; it has no binary upload or document-storage service.


## Evidence intake adapter (disabled by default)

The package now contains a fail-closed evidence-intake orchestration contract in `app/business_registry_evidence.py`. It defines quarantine-storage and malware-scanner adapter interfaces and the required quarantine → scan → promote sequence, with server-side SHA-256 calculation, format-signature checks, and a size limit. The feature flag is `BUSINESS_REGISTRY_EVIDENCE_UPLOAD_ENABLED` and defaults to `false`.

No production storage adapter, malware scanner, upload HTTP endpoint, or document download endpoint is included. Enabling the flag alone is insufficient: the service also requires explicitly injected adapters. This module is an integration seam tested with in-memory fakes, not an approved document-handling service. Keep it disabled until approved storage, scanning, identity-bound upload authorisation, audit, retention, and security review are in place.


The storage adapter contract includes deletion from both quarantine and clean namespaces. If promotion throws after moving an object, intake attempts cleanup in both locations; if either cleanup fails, it raises an explicit EvidenceCleanupError so the object must be treated as orphaned/unavailable and reconciled. This is best-effort compensation, not an atomic transaction or a guarantee that external object storage cannot retain an orphan. The module also provides an EvidenceUploadBoundary seam. It requires a server-verified principal, checks applicant ownership or Balochistan Registrar authority scope, and requires a pre-intake audit event before accepting file bytes. Its protocols are tested with fakes only: there is no OIDC/database principal resolver, production audit sink, production storage/scanner adapter, or HTTP upload route. The caller must derive the principal and application owner from trusted authentication and database state; never populate it from request fields. If the completion audit fails after promotion, the receipt is not returned and must not be attached; operational reconciliation/hold handling is still required. This is not a production-ready or tamper-proof audit implementation.
