# Pakistan National Business Registry (synthetic demonstrator)

## Scope

A unified national business identity and verification API with separate federal and provincial registrar responsibilities. It has its own database and persistence models; it does not reuse civil-registry tables or credentials.

Supported classifications:
- Private limited company — federal / SECP-style
- Single member company — federal / SECP-style
- Public limited company — federal / SECP-style
- Section 42-style non-profit company — federal / SECP-style
- Foreign company — federal / SECP-style
- Limited liability partnership — federal / SECP-style
- Partnership firm — provincial registrar
- Sole proprietorship — provincial business identity registrar

These are prototype classifications, not a definitive legal opinion. Actual authority, eligibility, forms, name restrictions, fees, filings and statutory workflows must be checked against current federal and provincial law. A sole proprietorship is not a company incorporated by SECP; this prototype models a provincial business identity record only.

## Workflow and API

1. Applicant creates a synthetic name reservation and supplies entity classification, contact/address details and principals.
2. Provincial entities must identify their registering province.
3. Applicant submits the reserved name.
4. Registrar advances the application through review, approval, rejection, suspension or dissolution.
5. Approval generates a synthetic registration number.
6. Public verification returns only registration number, name, entity type, authority, province and active status.

Endpoints:
- GET /health/ready
- GET /api/v1/business-registry/entity-types
- POST /api/v1/business-registry/businesses
- POST /api/v1/business-registry/businesses/{business_id}/submit
- POST /api/v1/business-registry/businesses/{business_id}/workflow (registrar-only)
- GET /api/v1/business-registry/businesses/{business_id}
- GET /api/v1/business-registry/verify/{registration_number}
- GET /api/v1/business-registry/search?q=...
- POST /api/v1/business-registry/businesses/{business_id}/filings (active businesses only)
- GET /api/v1/business-registry/businesses/{business_id}/filings (registrar-only)
- POST /api/v1/business-registry/filings/{filing_id}/decision (registrar-only)
- POST /api/v1/business-registry/businesses/{business_id}/ownership-changes
- GET /api/v1/business-registry/businesses/{business_id}/ownership-changes (registrar-only)
- POST /api/v1/business-registry/ownership-changes/{change_id}/decision (registrar-only)
- POST /api/v1/business-registry/registrars/credentials (provisioning-only; returns the API key once)
- GET /api/v1/business-registry/registrars/credentials (provisioning-only; never returns key material)
- POST /api/v1/business-registry/registrars/credentials/{credential_id}/revoke (provisioning-only)
- POST /api/v1/business-registry/registrars/credentials/{credential_id}/rotate (provisioning-only; issues a replacement and revokes the old key atomically)

Set BUSINESS_REGISTRY_DATABASE_URL to a dedicated PostgreSQL URL for a managed deployment; the isolated local prototype defaults to SQLite. Apply its independent migration chain from `apps/federal/business-registry/` with: `alembic upgrade head`. Compose starts the service on localhost port 8700 and applies this migration before Uvicorn. The API readiness endpoint verifies database connectivity, and Alembic is the only schema-creation mechanism. Managed credential provisioning uses BUSINESS_REGISTRY_CREDENTIAL_PEPPER to HMAC-SHA256 hash issued registrar API keys before storage. For individually attributable credential administration, configure BUSINESS_REGISTRY_PROVISIONERS as a JSON list of operator_id, api_key and roles entries; each operator must have the CREDENTIAL_ADMIN role. Each issue/revoke record then stores that operator_id in created_by/revoked_by. Protect these operator API keys as deployment secrets and rotate them through deployment configuration. BUSINESS_REGISTRY_PROVISIONING_KEY remains a transitional shared bootstrap key; remove it after individual operators are configured because it records only a generic legacy-shared-provisioner identity. Keep the pepper and operator API keys in the deployment secret store; do not reuse them as registrar API keys. Use POST /api/v1/business-registry/registrars/credentials with X-Registry-Provisioning-Key to issue a credential. Supply registrar_id, authority (FEDERAL_SECP or PROVINCIAL_REGISTRAR), roles (REGISTRAR, SUPERVISOR, AUDITOR), an optional province for provincial registrars, and an optional timezone-aware expires_at. The raw API key is returned only once. Store it securely; the database stores only its keyed hash. List credentials through the provisioning-only GET endpoint, revoke with the POST revoke endpoint, or rotate an active credential through the POST rotate endpoint. Rotation preserves registrar scope, roles and expiry, creates a replacement key, and revokes the previous key in one database transaction. The replacement raw key is returned only once. Revocation is immediate for subsequent authenticated requests. Pepper rotation invalidates all previously issued managed credentials unless hashes are deliberately re-keyed. Static BUSINESS_REGISTRY_REGISTRAR_KEYS remain supported as a transitional configuration option. The legacy BUSINESS_REGISTRY_ADMIN_KEY remains an all-jurisdiction development bypass; unset it when using scoped credentials. These are prototype API-key controls, not production identity management. MFA, rate limits, secure operator identity, automated rotation, and X-Road Security Server-enforced consumer identity remain required before production.

Run locally from backend:
    BUSINESS_REGISTRY_DATABASE_URL=sqlite:///./business_registry_synthetic.db BUSINESS_REGISTRY_ADMIN_KEY='replace-me' uvicorn app.business_registry_main:app --reload --port 8700

Run tests from backend:
    python -m pytest tests/test_business_registry_api.py

## Data protection and legal boundary

Synthetic records and identity references only. Do not enter real CNICs, personal data or live applications. Public verification is data-minimized. Production requires lawful-basis analysis, privacy notices, retention rules, correction procedures, encryption/key management, immutable audit retention, anti-abuse controls, and agreements with competent authorities.

## Follow-up increments

- MFA, secure operator identity, automated credential rotation and X-Road Security Server-enforced consumer identity.
- Standalone Alembic migration environment and managed PostgreSQL deployment.
- Name rules, reservation expiry, evidence checklist and document metadata.
- Share capital, share classes, ownership change history and beneficial-owner access controls.
- Annual returns, statutory event filings, charges, branches, foreign-company particulars and dissolution.
- Dedicated X-Road service publication and Security Server ACLs. Never trust a caller-supplied X-Road header as identity proof.
- Provincial registrar adapters for all provinces and territories.

## Statutory filing workflow (synthetic)

The next increment records filing metadata independently from incorporation status. Supported filing categories are annual returns, director changes, registered-office changes, share allotments, charge registrations, beneficial-ownership updates, accounts filings and dissolution notices. Applicants may submit metadata only for an active registration. Registrar decisions are limited to ACCEPTED or REJECTED, are single-use, and record a decision timestamp and corresponding business-registry audit event. Filing listings and decisions require the configured registrar key.

The filing payload is structured metadata, not a document-upload facility or a legal filing gateway. Do not submit real personal, financial, commercially confidential or identity data. Reporting obligations, statutory deadlines, validation rules and document evidence must be configured separately for each competent federal or provincial authority before any real-world use.

## Ownership and share-capital changes (synthetic)

Active businesses can submit proposed shareholder, director, partner or beneficial-owner records through an ownership-change request. Shareholder percentages must total 100 percent when shareholders are supplied; entity-specific principal rules continue to apply. Optional authorized and paid-up share capital values are recorded in PKR, and paid-up capital cannot exceed authorized capital. A pending request blocks another ownership-change request for the same business until a registrar decides it.

Only an authenticated registrar can accept or reject a request. Acceptance replaces the current principal list and applies supplied capital values; the full proposal, submitter, decision, timestamp and registrar note remain in the ownership-change history and business event audit. Registrar access supports individual environment-configured API credentials scoped to federal/provincial authority and, for provincial registrars, province. The legacy shared development key remains an optional compatibility bypass and must be unset when scoped credentials are enabled. This workflow is not a statutory share transfer, SECP filing, or legally authoritative beneficial-ownership register.

Each ownership-change record now retains both the principal list before submission and the proposed list. Accepted changes update the current business owner table while the before/after snapshots remain available in the registrar-only change history. Historical snapshots are not a substitute for statutory instruments or beneficial-owner verification.


## Applicant identity and operational limitations

The current synthetic intake endpoints do not authenticate applicants. The `applicant_reference` and `submitted_by` fields are caller-supplied attribution values, not verified identities or proof of authority. This is acceptable only for isolated synthetic demonstrations. Do not expose the intake endpoints as a public filing channel or submit real personal, financial, identity, or commercially confidential data. A production implementation requires an approved applicant identity and authorization model, MFA or equivalent assurance, rate limiting and abuse controls, evidence/document lifecycle, privacy notices, retention and correction procedures, and authority-approved legal rules.

The container runs Alembic migrations before startup. The API does not create missing tables implicitly. `/health/ready` checks the configured database connection and returns HTTP 503 if it is unavailable. For local Compose, managed registrar credentials require a secret pepper and individually identified credential administrators configured through `BUSINESS_REGISTRY_CREDENTIAL_PEPPER` and `BUSINESS_REGISTRY_PROVISIONERS`; these values must be supplied through an untracked `.env` or secret manager.
