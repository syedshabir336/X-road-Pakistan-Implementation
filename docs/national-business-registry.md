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

Set BUSINESS_REGISTRY_DATABASE_URL to a dedicated PostgreSQL URL. The isolated prototype defaults to SQLite. Apply its independent migration chain from backend with: alembic -c business_registry_alembic.ini upgrade head. Compose starts the service on localhost port 8700 and applies this migration before Uvicorn. Set BUSINESS_REGISTRY_ADMIN_KEY to a long random secret before enabling registrar workflow; without it the workflow fails closed with HTTP 503. This shared-key gate is a temporary development scaffold, not production authentication. Replace it with individual authority-scoped registrar accounts, MFA, audit sessions and X-Road Security Server-enforced consumer identity before deployment.

Run locally from backend:
    BUSINESS_REGISTRY_DATABASE_URL=sqlite:///./business_registry_synthetic.db BUSINESS_REGISTRY_ADMIN_KEY='replace-me' uvicorn app.business_registry_main:app --reload --port 8700

Run tests from backend:
    python -m pytest tests/test_business_registry_api.py

## Data protection and legal boundary

Synthetic records and identity references only. Do not enter real CNICs, personal data or live applications. Public verification is data-minimized. Production requires lawful-basis analysis, privacy notices, retention rules, correction procedures, encryption/key management, immutable audit retention, anti-abuse controls, and agreements with competent authorities.

## Follow-up increments

- Individual registrar identities, MFA and authority/jurisdiction-scoped permissions.
- Standalone Alembic migration environment and managed PostgreSQL deployment.
- Name rules, reservation expiry, evidence checklist and document metadata.
- Share capital, share classes, ownership change history and beneficial-owner access controls.
- Annual returns, statutory event filings, charges, branches, foreign-company particulars and dissolution.
- Dedicated X-Road service publication and Security Server ACLs. Never trust a caller-supplied X-Road header as identity proof.
- Provincial registrar adapters for all provinces and territories.
