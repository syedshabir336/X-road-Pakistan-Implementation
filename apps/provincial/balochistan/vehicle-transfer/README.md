# Balochistan vehicle registry and ownership transfer

This service is the vehicle-registry and ownership-transfer component of the replacement platform. It owns a local vehicle registry, transfer application lifecycle, biometric evidence references, ownership history and audit events. It no longer treats transfer approval as an intentionally unreachable placeholder.

## Implemented workflow

1. **Controlled registry load:** an authorised Excise staff account imports a migrated vehicle record using synthetic or approved migration references. Registration and chassis references are unique.
2. **Citizen application:** the seller and buyer references are submitted against a known vehicle. The service verifies that the chassis matches, the seller is the current recorded owner, the vehicle is active, taxes are clear and no legal/administrative hold exists.
3. **Identity evidence:** seller and buyer must each have a provider-authenticated biometric verification event. Applicants cannot self-assert verification and the platform stores no biometric templates.
4. **Excise decision:** an authorised staff action may request information, reject the request or approve it after both identity events and a fresh registry eligibility check.
5. **Atomic ownership update:** approval changes the platform's current owner, writes a unique ownership-history entry, completes the application and records an audit event in one SQLite transaction. A second or stale approval cannot silently transfer the vehicle again.

## Run

`pip install -r requirements.txt && uvicorn app.main:app --reload`

Configure independent `DB_PATH`, a strong `AGENCY_TOKEN`, and the biometric adapter's `BIOMETRIC_PROVIDER_TOKEN` and `BIOMETRIC_PROVIDER_SECRET`. Staff-only registry and review operations fail closed without the staff token. Biometric evidence intake fails closed until provider credentials are configured.

## API outline

- `POST /api/v1/registry/vehicles` — staff-only controlled import / initial registration.
- `GET /api/v1/registry/vehicles/{registration_reference}` — staff-only registry view.
- `POST /api/v1/transfers` — citizen transfer application.
- `POST /api/v1/transfers/{reference}/biometric-events` — provider-authenticated seller/buyer evidence.
- `POST /api/v1/transfers/{reference}/review?decision=APPROVED|REJECTED|MORE_INFORMATION` — staff decision.
- `GET /api/v1/transfers/{reference}` — minimal public status.
- `GET /api/v1/transfers/{reference}/history` — staff-only audit history.
- `GET /api/v1/registry/vehicles/{registration_reference}/ownership-history` — staff-only ownership chain.

## Security and deployment boundary

The current provider adapter uses HMAC only as a development integration seam. Replace it with the biometric provider's approved asymmetric signature/mTLS scheme, certificate rotation, assertion freshness and replay controls before production. Add production-grade staff RBAC/MFA, rate limiting, database migrations, encrypted backups, tamper-evident external audit, monitoring, disaster recovery and security testing. The simple shared agency token is for the isolated pilot only.

The application now performs ownership transfer **inside the replacement platform registry**. This does not by itself authorise legal cutover or prove that a migrated registry is complete. Before the replacement registry becomes the legally authoritative motor register, the Department/MRA must approve the data model and migration reconciliation, establish the biometric provider agreement, approve fee/tax/arrears and theft/lien checks, define exceptions and appeals, certify the platform, and formally declare cutover. Do not operate this pilot as a public production registry before those gates are met.


## Citizen portal and proposed integration

The responsive pilot portal is served at `/`; it supports synthetic transfer intake and privacy-minimised status lookup. The replacement-platform ownership lifecycle is described above; legal cutover remains subject to Excise/MRA approval. See [`integration-contract.yaml`](integration-contract.yaml) for a proposed Excise/MRA interface only. No Excise or biometric provider system is connected.
