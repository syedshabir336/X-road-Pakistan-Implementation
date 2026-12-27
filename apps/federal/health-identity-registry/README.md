# National Health Identity (NHI) registry

**Status: synthetic integration sandbox only. No real CNIC, passport, visa or government data.** Foreign-national passport, visa and provincial assertions are requested from project-owned synthetic provider services through the SS2 consumer Security Server; there is no runtime dependency on FIA, DGIP, NADRA or provincial police.

This service issues an opaque synthetic National Patient Identifier (NPI), keeps identity-document references separate from clinical records, and models three workflows:

- Citizen identity registration for CNIC, NICOP, CRC or POC, with a local synthetic identity-provider workflow (the citizen adapter remains a separate project service).
- Foreign-national registration using passport metadata plus a visa reference/category/expiry, through the internal X-Road foreign-national registry provider (passport and visa services).
- Temporary identity creation for emergency or unknown patients, without requiring documents.

The service stores a keyed HMAC fingerprint and last four characters for matching; it does not store the submitted document number or visa reference in plaintext. Configure a strong unique `NHI_FINGERPRINT_SECRET` outside source control. A synthetic `DEMO-VERIFIED` document value is a test fixture only and has no evidentiary value.

## Run

```bash
docker compose up --build -d health-identity-registry
curl http://localhost:8900/health/ready
```

Swagger UI: http://localhost:8900/docs

## Demo configuration

```dotenv
NHI_REGISTRAR_TOKENS={"replace-with-random-token":{"actor_id":"registrar-demo","roles":["REGISTRAR"]}}
NHI_PATIENT_TOKENS={"replace-with-random-patient-token":"npi-demo-patient1"}
NHI_FINGERPRINT_SECRET=replace-with-a-long-random-secret
NHI_HEALTH_EXCHANGE_LINK_TOKEN=replace-with-a-separate-high-entropy-secret
NHI_HEALTH_EXCHANGE_LINK_URL=http://health-exchange-api:8000/api/v1/identity-links
NHI_XROAD_CLIENT_ID=TEST/GOV/PK-DEMO-FEDERAL/HEALTH-IDENTITY
NHI_XROAD_PASSPORT_VERIFY_URL=http://ss2:8080/r1/TEST/GOV/PK-DEMO-FOREIGN-REGISTRY/FOREIGN-NATIONALS/ForeignNationalRegistry/api/v1/passports/verify
NHI_XROAD_VISA_VERIFY_URL=http://ss2:8080/r1/TEST/GOV/PK-DEMO-FOREIGN-REGISTRY/FOREIGN-NATIONALS/ForeignNationalRegistry/api/v1/visas/verify
NHI_XROAD_PROVINCIAL_VERIFY_URL=http://ss2:8080/r1/TEST/GOV/PK-DEMO-FOREIGN-REGISTRY/FOREIGN-NATIONALS/ForeignNationalRegistry/api/v1/provincial-registrations/verify
```

Empty credential maps fail closed. Tokens are local demo mappings, not government-issued credentials or production identity proofing.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/health`, `/health/ready` | Liveness/readiness |
| POST | `/api/v1/identities/citizens` | Register synthetic citizen |
| POST | `/api/v1/identities/foreigners` | Register synthetic foreign national |
| POST | `/api/v1/identities/temporary` | Emergency/unknown patient registration |
| POST | `/api/v1/identities/{npi}/verify` | Verify identity and read X-Road passport/visa assertions |
| GET | `/api/v1/me` | Patient reads their own identity profile and linked health systems (without raw document numbers) |
| POST | `/api/v1/identities/{npi}/provincial-registrations` | Add a synthetic provincial foreigner-registration assertion |
| POST | `/api/v1/identities/{npi}/provincial-registrations/{province_code}/verify` | Run the mock provincial Home Department/police adapter |
| POST | `/api/v1/identities/{npi}/crosswalks` | Registrar links a synthetic health-exchange/EHR subject and registers the HEALTH_EXCHANGE mapping |
| GET | `/api/v1/identities/{npi}/audit` | Registrar reads identity audit history |

## Government integration boundary

The intended adapter ownership is:

- **NADRA:** citizen identity/document verification and applicable alien-registration services.
- **FIA IBMS Directorate / FIA Immigration Wing:** immigration arrival/departure and traveller-status assertions.
- **Ministry of Interior / Directorate General of Immigration & Passports:** visa policy, issuance and authoritative visa-status decisions.
- **Provincial Home Departments and police Special Branch / foreigner-registration units:** local foreigner registration where legally required and authorized. Provincial registration assertions are returned by the same project's synthetic provider through X-Road, not by an external police or Home Department database.

These are separate authorities and datasets. This project has no access to their systems. The mock adapters are deterministic test doubles and must be replaced only through written authorization, documented APIs, purpose limitation, security review and agency-approved agreements. Never scrape or query restricted databases.

## Important safeguards and limitations

- Identity verification status and visa status are separate. An expired, unknown or unverified visa must not block emergency care or become a clinical access-control decision.
- A health-record consent grant is separate from identity proofing and immigration status.
- NPI is an internal random opaque identifier; CNIC/passport numbers are not database primary keys.
- Duplicate detection uses a keyed fingerprint for the same document type/country/document combination. It does not automatically merge people based on name or date of birth.
- Temporary identities can later be reconciled only through an authorized, audited human workflow; automated merge is not implemented.
- Patients can inspect their NPI, identity/visa status, document metadata and linked health systems through `GET /api/v1/me`; raw document and visa reference values are not returned. The patient portal can review and revoke health-exchange consent through the exchange's patient-authenticated consent APIs.
- A registrar-created HEALTH_EXCHANGE crosswalk is synchronously registered in the health exchange using a separate shared service secret. The exchange stores only the NPI-to-synthetic-patient-key mapping; clinical payloads remain in provider stores.
- The NHI callback uses the private Compose network in this sandbox, not X-Road. A production deployment should expose this operation through an authenticated, least-privilege X-Road service contract rather than reuse the local callback.
- The mock verification route is not cryptographic proof and does not contact NADRA, FIA, DGIP, Ministry of Interior or provincial police.
- This is not production-ready. Legal authority, privacy impact assessment, data-sharing agreements, identity proofing, MFA, key management, operational monitoring, incident response, clinical safety review and independent security testing are prerequisites.

## Internal X-Road foreign-national provider

Foreign-national registration calls passport and visa verification through the SS2 consumer Security Server. Provincial foreigner registration also calls the internal X-Road provider. There is no fallback to an external authority and no direct backend URL in the NHI client.

The provider is `apps/federal/synthetic-foreign-national-registry`; it owns a separate synthetic database and is exposed only behind the SS3 mTLS ingress. Configure `FOREIGN_REGISTRY_INGRESS_TOKEN` and operator-provisioned ingress certificates, then follow [X-Road provider onboarding](../../../xroad/deployment/foreign-national-xroad-onboarding.md). The X-Road member/service registrations and ACLs still require operator action in the local Central Server.

When SS2 or the provider service is unavailable, foreign-national verification fails closed with an upstream error. Emergency temporary identity creation remains available and is not blocked by immigration status.

### X-Road provider activation

The provider profile is deliberately fail-closed. Provision the ingress TLS certificate, SS3 internal TLS client certificate and private ingress token as described in [the ingress setup](../../../deploy/xroad-foreign-registry-ingress/README.md). Start the local consumer and provider Security Servers:

```bash
docker compose up -d cs ca ss2 health-identity-registry
docker compose --profile xroad-foreign-registry up --build -d foreign-national-registry-api foreign-national-xroad-ingress ss3
```

Then register the proposed members/subsystems in the Central Server, configure SS3's information-system URL as `https://foreign-national-xroad-ingress:8443`, publish the service contract, and grant the exact operations to the NHI consumer on SS2. Until those operator steps are completed, X-Road verification returns an upstream error; there is no direct-provider or external-agency fallback.

## First-party OIDC mode

The OIDC Compose overlay enables OIDC_REQUIRED for this service. In that mode, patient and staff bearer tokens are RS256 access tokens issued by the project's OIDC provider and validated against its JWKS, exact issuer and API audience. Patient authorization is derived from the PATIENT role and NPI claim; registrar access requires REGISTRAR; HIE clinician/pharmacy routes require their respective roles and organization identity claims. The default Compose configuration retains the original synthetic static-token mode for compatibility tests; use compose.oidc.yaml to enable OIDC enforcement.

Start the stack using the instructions in the root README and provision test identities through OIDC_BOOTSTRAP_USERS. The NPI-to-health-exchange crosswalk remains a separate, registrar-authorized operation. OIDC authentication does not replace patient ownership checks, consent, resource scoping or audit logging. Machine-to-machine provider API credentials remain on the existing service-specific mechanism and are not yet migrated.
