# National health information exchange

**Status: synthetic sandbox — not for real patient data.**

The executable API slice includes a synthetic two-hospital journey: a patient can see records contributed by two independent provider IDs, and can authorize a clinician at one hospital to retrieve permitted records contributed by the other. The API returns source-provider and recorded-time metadata for a consolidated timeline. The first executable API slice is now implemented. It is a local proof-of-concept only: demo tokens are configured by the operator, provider/clinician/pharmacy credentials are not issued by real authorities, prescription records are unsigned, and no live hospitals or pharmacies are connected.

Architecture and governance requirements: [national health exchange specification](../../../docs/national-health-information-exchange.md).

## Local run

From the repository root:

```bash
docker compose up --build -d health-exchange-api
curl http://localhost:8800/health/ready
```

Swagger UI: http://localhost:8800/docs

The service is published on loopback only. It uses two persistent stores:
- `health-provider-data`: provider-side clinical payloads in the local provider adapter simulation.
- `health-exchange-data`: record locators, consent grants, prescription state, and access audit events.

This split demonstrates data ownership boundaries but is still one local Compose deployment and one operator-controlled environment. It is not a distributed hospital federation.

## Demo credentials

Set these JSON maps in the local, untracked `.env` file before starting the service. Use unique random values for local testing and never commit them.

```dotenv
HEALTH_PROVIDER_API_KEYS={"replace-with-random-provider-key":"hospital-demo-001"}
HEALTH_PATIENT_TOKENS={"replace-with-random-patient-token":"demo-patient-0001"}
HEALTH_CLINICIAN_TOKENS={"replace-with-random-clinician-token":{"actor_id":"doctor-demo-1","organization_id":"hospital-demo-001","roles":["CLINICIAN"]}}
HEALTH_PHARMACY_TOKENS={"replace-with-random-pharmacy-token":"pharmacy-demo-001"}
NHI_HEALTH_EXCHANGE_LINK_TOKEN=use-a-separate-high-entropy-shared-secret
```

The service defaults to empty credential maps, so protected operations fail closed until credentials are configured. The identifiers and records must remain synthetic.

## Implemented endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/health`, `/health/ready` | Liveness and database readiness |
| POST | `/api/v1/identity-links` | NHI service creates an authenticated one-to-one NPI-to-patient-key mapping |
| POST | `/api/v1/providers/{provider_id}/patients/{patient_key}/records` | Provider submits a FHIR-shaped resource |
| POST | `/api/v1/patients/{patient_key}/consents` | Citizen grants organization-scoped resource consent |
| GET | `/api/v1/patients/{patient_key}/consents` | Citizen reviews active, expired and revoked consent grants |
| POST | `/api/v1/patients/{patient_key}/consents/{consent_id}/revoke` | Citizen revokes consent |
| GET | `/api/v1/patients/{patient_key}/records` | Citizen reads connected synthetic records, including source-provider and recorded-time metadata for a consolidated timeline |
| GET | `/api/v1/clinicians/patients/{patient_key}/records` | Clinician reads resources covered by active consent |
| POST | `/api/v1/providers/{provider_id}/prescriptions` | Demo prescriber creates an unsigned synthetic prescription |
| GET | `/api/v1/pharmacies/prescriptions/{prescription_id}/verify` | Pharmacy verifies demo status |
| POST | `/api/v1/pharmacies/prescriptions/{prescription_id}/dispense` | Pharmacy records one atomic demo dispense |
| GET | `/api/v1/patients/{patient_key}/access-history` | Citizen views access and consent audit events |

Provider credentials map to a provider ID; clinician credentials map to an actor and organization; pharmacy credentials map to a pharmacy ID. Patient tokens may map either to a synthetic exchange patient key or to an NPI already linked by the registrar. The patient consent dashboard is self-service: the authenticated patient can list grants, see their status and expiry, and revoke access without a registrar. It never exposes another patient's grants. No CNIC field or raw national identifier is accepted by these routes.

### NPI identity linking

The NHI registrar creates a `HEALTH_EXCHANGE` crosswalk. NHI calls the exchange's internal `POST /api/v1/identity-links` operation using the shared `NHI_HEALTH_EXCHANGE_LINK_TOKEN`. The exchange enforces one-to-one NPI/patient-key links and supports idempotent retries for the same pair. Patient tokens mapped to that NPI can then read their own records and grant/revoke consent using the NPI in the route; clinicians can request records by NPI and remain subject to the existing organization/resource-type consent checks.

The link operation is an internal Compose-network integration for this sandbox, not an X-Road transaction. Keep the shared secret out of source control and rotate it independently. A production deployment must move this operation behind an authenticated X-Road service contract and stronger identity-bound patient authentication.

## Test

```bash
cd apps/federal/health-information-exchange
python -m pip install -r requirements.txt
python -m pytest -q
```

GitHub Actions runs the same test suite on changes to this application.

## Important limitations

- The FHIR-shaped resources are not yet validated against an approved Pakistan FHIR R4 implementation guide or terminology package.
- The provider-side SQLite store is a local adapter simulation, not a hospital EHR.
- The exchange database stores locators and policy state, but both databases run under one local service and deployment boundary.
- Demo tokens are static configuration mappings, not OAuth/OIDC, MFA, verified professional credentials, or national patient identity proofing.
- Consent is a simple organization/resource-type/time-window grant. It is not a complete legal basis, representative/guardian model, sensitive-data policy, or purpose-based policy engine.
- Prescription events are explicitly unsigned and synthetic. No real prescriber licensing, signing key, pharmacy accreditation, controlled-medicine policy, partial fills, or clinical decision support is implemented.
- No real patient data, CNIC, NADRA integration, hospital, lab, pharmacy, or live X-Road trust-domain connection is present.

Do not deploy for clinical use or put real patient information into this service. A real pilot requires legal authority, governance, security and privacy assessment, independent clinical safety review, provider agreements, identity proofing, key management, and external interoperability conformance testing.

## First-party OIDC mode

The OIDC Compose overlay enables OIDC_REQUIRED for this service. In that mode, patient and staff bearer tokens are RS256 access tokens issued by the project's OIDC provider and validated against its JWKS, exact issuer and API audience. Patient authorization is derived from the PATIENT role and NPI claim; registrar access requires REGISTRAR; HIE clinician/pharmacy routes require their respective roles and organization identity claims. The default Compose configuration retains the original synthetic static-token mode for compatibility tests; use compose.oidc.yaml to enable OIDC enforcement.

Start the stack using the instructions in the root README and provision test identities through OIDC_BOOTSTRAP_USERS. The NPI-to-health-exchange crosswalk remains a separate, registrar-authorized operation. OIDC authentication does not replace patient ownership checks, consent, resource scoping or audit logging. Provider machine identities use the OIDC client_credentials grant and must present a PROVIDER role, xroad.service scope and provider_id claim. Other departmental machine-to-machine adapters remain on their existing X-Road trust controls until separately migrated.
