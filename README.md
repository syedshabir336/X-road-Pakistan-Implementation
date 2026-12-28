# Pakistan X-Road — standalone national digital public infrastructure

A standalone, synthetic-data reference implementation for a future Pakistan-wide digital public infrastructure using X-Road as its secure inter-organisational exchange layer. It is designed as a new system, not an adapter, extension, or integration project for any existing Pakistani government platform or third-party national framework.

## Standalone implementation rule

This repository defines its own domain services, data contracts, identity references, application workflows, persistence boundaries, security policies, and operational model. HEC, IBCC, examination-board and other published rules may be represented as policy requirements, but this project does not connect to their live portals, APIs, databases, registries, or identity systems. No existing Pakistani government framework is a runtime dependency. X-Road is the chosen interoperability transport and trust layer; the national member/subsystem model and service contracts will be designed independently for this future implementation. See [the standalone architecture and non-integration boundary](docs/standalone-future-architecture.md).

> **Production status: NO-GO.** This repository is not production-ready and is not authorized for real government, identity, education, business, civil-registration, or health data. The Compose topology and credentials are local demo assets. Review the [production readiness gate](docs/production-readiness-gate.md); every applicable gate requires evidence and formal approval before any production use.

> **Independent citizen-led proof of concept — not an official government project.** This software is an independent proof of concept created by a citizen for learning, experimentation, and demonstration. It is not sponsored, funded, endorsed, operated, or owned by the Federal Government of Pakistan, any provincial government, ministry, department, agency, public authority, or NADRA. No federal or provincial entity has commissioned or authorized this project. The software does not connect to, access, retrieve, process, or consume records or systems belonging to any government department or ministry. No sensitive, confidential, classified, privileged, or secret government data is used or consumed. All included records and identifiers are fictional synthetic test data created solely for this project. This disclaimer does not imply any government affiliation, approval, partnership, or endorsement. **Development/demo only:** never use the included test credentials, test CA, or Docker demo topology in production.

## Initial scope

- Synthetic NADRA-style identity service (FastAPI) with search, lookup, and identity verification.
- PostgreSQL persistence with deterministic synthetic seed data.
- X-Road 7 local test topology: Central Server, test CA, management/provider Security Server, consumer Security Server, and a separate provincial/provider Security Servers, including a dedicated SS5 for Balochistan civil registration.
- A dedicated OpenAPI 3 description for publishing the synthetic identity-verification endpoint through X-Road.
- A federal consumer FastAPI route that invokes the provider through SS2's client-proxy interface.
- Independent Sindh, Punjab, KP, and Balochistan provincial provider APIs, each with its own SQLite database, synthetic district directory, and X-Road-ready OpenAPI description.
- Balochistan local-government birth, death, and marriage registration workflow API with synthetic-only applications, status transitions, and audit history.
- Docker Compose orchestration for local development.

## Architecture

```text
Citizen / agency clients
         |
         v
  Synthetic NADRA API (FastAPI) ---- PostgreSQL
         |
         v
  Provider X-Road Security Server (SS1)
         ^
         | X-Road signed/encrypted messages
         |
  Consumer X-Road Security Server (SS2)
         |
         v
  Federal consumer API (SS2)       Sindh directory API (SS3)\n                                    Punjab + KP directory APIs

             X-Road Central Server
                     |
             Test CA / OCSP / TSA
```

The compose topology is a **local X-Road test environment**, not a configured national trust domain. Initial member registration, global configuration, certificates, service descriptions, and ACLs must be completed in the X-Road admin interfaces before X-Road-mediated requests will work. The NADRA API can be exercised directly while that setup is completed.


## Department-owned application layout

The repository is organised as a monorepo with explicit departmental ownership boundaries:

```text
apps/
  federal/
    identity-provider/
    interoperability-consumer/
    business-registry/
  provincial/
    sindh/
    punjab/
    khyber-pakhtunkhwa/
    balochistan/
      civil-registration/
```

Independent source extractions now include `apps/federal/identity-provider/`, `apps/federal/business-registry/`, `apps/federal/interoperability-consumer/`, the Sindh, Punjab, and Khyber Pakhtunkhwa provincial directory apps, and separate Balochistan directory and civil-registration apps. All extracted applications have passed their standalone test and Docker-build workflows. The root Compose topology now builds the federal identity provider, federal consumer gateway, all four provincial directory providers, Balochistan civil-registration, and federal business registry from their own application directories. Civil-registration and business-registry Alembic histories are packaged with their respective services and run before startup. The Compose configuration validation workflow and compatibility backend regression tests have passed for the initial cutover. The legacy `backend/` tree remains temporarily for compatibility regression tests and migration reference only; root Compose no longer builds services from it. It is not the active source for the extracted applications.

The legacy backend's remaining contents, migration ownership, and deletion gates are tracked in the [legacy backend retirement audit](docs/legacy-backend-retirement.md).\n\nThe target operating model is independent departmental maintenance and release: no cross-department imports or shared databases, separate secrets and runtime identities, and versioned X-Road/API contracts for interdepartmental exchange. A manual [department image publishing workflow](.github/workflows/publish-department-app-image.yml) can publish one selected app to GHCR from `main`; it does not perform a production deployment. See [application ownership boundaries](apps/README.md), [federal apps](apps/federal/README.md), and [provincial apps](apps/provincial/README.md).

## Requirements

- Docker Engine and Docker Compose plugin
- 4+ vCPU, 16 GB RAM recommended for the complete X-Road test topology
- Ports available: 4000, 1000, 2000, 3000, 8888, 8000, 8100, 8200, 8300, 8400, 8500, 5432, 8800 (civil API port 8600 only with developer override)

## Start

1. Copy environment defaults:

   ```bash
   cp .env.example .env
   ```

2. Start the services:

   ```bash
   docker compose up --build -d
   docker compose ps
   ```

3. API documentation: http://localhost:8000/docs

4. Health check:

   ```bash
   curl http://localhost:8000/health
   ```

5. Search synthetic citizens:

   ```bash
   curl 'http://localhost:8000/api/v1/citizens?name=Ayesha'
   ```

6. Retrieve a seeded record:

   ```bash
   curl http://localhost:8000/api/v1/citizens/PK-SYN-000001
   ```

7. Verify identity using the deliberately fictional CNIC-format identifier:

   ```bash
   curl -X POST http://localhost:8000/api/v1/identity/verify \
     -H 'Content-Type: application/json' \
     -d '{"cnic":"00000-0000000-0"}'
   ```

All returned records include `data_classification: "SYNTHETIC"`. Identifiers use reserved demo patterns and are not valid government credentials.

## Local X-Road interfaces

| Component | Local URL | Demo login |
|---|---|---|
| Central Server | https://localhost:4000 | xrd / secret |
| Provider/management SS1 | https://localhost:1000 | xrd / secret |
| Consumer SS2 | https://localhost:2000 | xrd / secret |
| Sindh provider SS3 | https://localhost:3000 | xrd / secret |
| Balochistan civil registry SS5 | https://localhost:5000 | xrd / secret |
| Test CA | http://localhost:8888/testca/ | — |

Browser certificate warnings are expected for this local test CA. These interfaces and credentials are for isolated local testing only. Do not expose them to the internet.

The local X-Road containers provide an isolated protocol test environment only. They are not connected to any external national platform, government network, or production trust domain. The future Pakistan trust domain, member identities, service contracts, governance, certificate policy, and operational procedures are project-specific design work.

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Liveness |
| GET | `/health/ready` | Readiness check, including database connectivity |
| GET | `/api/v1/federal/xroad/status` | Reports whether X-Road client settings are present (does not test connectivity) |
| GET | `/api/v1/citizens` | Search synthetic records |
| GET | `/api/v1/citizens/{citizen_id}` | Retrieve synthetic record |
| POST | `/api/v1/identity/verify` | Provider-side synthetic identity verification |
| POST | `/api/v1/federal/identity/verify` | Federal consumer route; sends request through X-Road when configured |
| GET | `/api/v1/federal/balochistan/local-government-offices` | Federal consumer reads Balochistan office directory through SS2 |
| GET | `/xroad/openapi.json` | Minimal OpenAPI 3 description to import on SS1 |
| GET | `/api/v1/families/{family_id}` | Retrieve synthetic family group |

The independent Sindh provider is available at `http://localhost:8200/docs`; Punjab at `http://localhost:8300/docs`; KP at `http://localhost:8400/docs`; and Balochistan at `http://localhost:8500/docs`. The Balochistan civil-registration demonstrator is private by default; for local Swagger access only, start it with `docker compose -f compose.yaml -f compose.dev.yaml up -d --build balochistan-civil-api` and use `http://localhost:8600/docs` (birth, death and marriage submissions, review workflow and history, plus a synthetic local-government office directory at `/api/v1/balochistan/local-government-offices`). It uses a separate persistent SQLite volume and synthetic data only; registration submissions must reference a known synthetic office code, and office/district fields are populated from the demo directory. It does not issue legally valid certificates. Protected routes use database-backed multi-role accounts and revocable role-scoped API keys. Bootstrap the first System Administrator with `BALOCHISTAN_CIVIL_BOOTSTRAP_USERS` and configure a signing secret of at least 32 bytes in `BALOCHISTAN_CIVIL_AUTH_SECRET`. Account status and role changes are enforced immediately; district/office jurisdiction is enforced in addition to roles. The default Compose deployment keeps the civil API private to SS5, requires an approved X-Road consumer identity and publishes no host port for it; use `compose.dev.yaml` only for isolated local Swagger exploration. The NIIS X-Road Central Server and SS5 Security Server provide the separate organisation/certificate trust and service ACL layer. This is an experimental demonstrator only; do not expose it publicly or use real citizen data. See [the X-Road-aligned civil registry administration guide](docs/balochistan-civil-database.md). Their list and lookup routes are respectively `/api/v1/sindh/districts`, `/api/v1/punjab/districts`, `/api/v1/kp/districts`, and `/api/v1/balochistan/districts`, each with a `/{district_code}` lookup route. Each provider has its own persistent SQLite volume and fictional directory entries.

Search supports `name`, `district`, `province`, and `limit`. Do not add real CNICs or personal information to this demo.

See [`docs/xroad-bootstrap.md`](docs/xroad-bootstrap.md) for the member identifiers, SS1 OpenAPI import URL, SS2 client-proxy URL, and manual registration/access-right sequence. The federal consumer container listens on `http://localhost:8100`; it must be configured with the real local SS2 client-proxy URL only after the X-Road trust domain and provider access right are active.

## Legal Texts

- [UK General Data Protection Regulation (UK GDPR)](docs/legal/uk-gdpr.md) — project legal-reference note and official consolidated legislation link.

The UK GDPR is included as a comparative reference; its applicability to this Pakistan-focused proof of concept must be assessed separately. The repository includes a text conversion of the supplied legislation PDF; verify against the official consolidated legislation before relying on it.

## Data and security boundaries

- Seed data is generated from fictional names and locations; no external data source is used.
- No biometric templates, photographs, real CNICs, or real identity lookups are implemented.
- No government, ministry, department, or agency database or information system is connected to or queried by this project.
- The API is a demo provider service. X-Road provides transport-level trust, message signing, encryption, and auditability; it does not itself decide whether a user is legally entitled to access a dataset.
- Before any production use: threat model, legal authority, privacy impact assessment, data minimisation, consent/other lawful basis, role-based access, purpose limitation, key management/HSM, monitoring, backups, disaster recovery, independent security review, and formal X-Road trust-domain governance are required.
- Never put real citizen data in test environments or commit secrets to Git.



### National health information exchange

The proposed national health-record and e-prescription domain is specified in [the Pakistan National Health Information Exchange architecture](docs/national-health-information-exchange.md). A first synthetic sandbox API now demonstrates provider record submission, citizen record retrieval, consent grants/revocation, clinician access checks, audit history, and an unsigned e-prescription/pharmacy workflow. Start it with `docker compose up --build -d health-exchange-api` and open `http://localhost:8800/docs`. This remains a local demonstrator: no real patient data, national identity integration, participating hospitals, or production clinical services are connected. See [the health-exchange app guide](apps/federal/health-information-exchange/README.md).

### Education domain demonstrator

The standalone education-domain application includes synthetic workflows for institutional records, examination credentials, IBCC-style equivalence and HEC Deeni Asnad policy cases. Its local officer and student portals are project-owned demonstration interfaces, not copies of or integrations with official portals. Policy rules are modeled from published material; decisions remain synthetic and have no legal effect. See [the education application design](apps/federal/education-registry/README.md).

## Development

Run the standalone application tests (Python 3.12 and each app's requirements installed):

```bash
for app in \
  apps/federal/identity-provider \
  apps/federal/interoperability-consumer \
  apps/federal/business-registry \
  apps/provincial/sindh \
  apps/provincial/punjab \
  apps/provincial/khyber-pakhtunkhwa \
  apps/provincial/balochistan \
  apps/provincial/balochistan/civil-registration; do
  (cd "$app" && python -m pytest -q) || exit 1
done

Run the health-exchange sandbox tests separately:

```bash
cd apps/federal/health-information-exchange
python -m pytest -q
cd ../../..
```

Run the retained legacy compatibility regression suite separately:

```bash
cd backend
python -m pytest -q
```

Check department import/build boundaries and Compose configuration:

```bash
python scripts/check-department-boundaries.py
docker compose --env-file .env.example config --quiet
```

The Balochistan civil-registration and federal business-registry services each use their own Alembic migrations; Docker Compose applies them before the APIs start. See [`docs/balochistan-civil-database.md`](docs/balochistan-civil-database.md) for local migration, upgrade, downgrade, and test instructions.\n\n## Roadmap

1. Synthetic NADRA-style identity service and reproducible seed dataset.
2. Complete X-Road local trust-domain bootstrap and publish the identity service.
3. Complete the legacy backend retirement after compatibility-only tests and migration references are separated or retired.
4. Add per-department image publishing and environment-specific deployment automation.
5. Complete production architecture reviews, legal authority, security controls, operational ownership, and X-Road trust-domain governance before any real-data use.

## License

TBD. No license has been selected yet; do not assume the repository is open for unrestricted reuse.


## National health identity and foreign-national registration sandbox

The synthetic National Health Identity registry issues opaque demo NPIs, supports citizen, foreign-national and temporary emergency identity workflows, and models separate NADRA, FIA/immigration and provincial foreigner-registration adapters. It is not connected to government databases and must not receive real identity or patient data. See [NHI registry documentation](apps/federal/health-identity-registry/README.md) and the [Pakistani authority/integration architecture](docs/national-health-identity-architecture.md).

 
### Synthetic foreign-national X-Road services

The National Health Identity registry now queries project-owned synthetic passport, visa and provincial foreigner-registration services through the internal X-Road consumer/provider Security Servers (SS2/SS3). See [provider implementation](apps/federal/synthetic-foreign-national-registry/README.md) and [X-Road onboarding instructions](xroad/deployment/foreign-national-xroad-onboarding.md). This simulation has no live dependency on FIA, DGIP, NADRA or provincial police and does not represent official government verification.


## First-party OpenID Connect identity service

The project now includes a separately deployable, project-owned OIDC provider for the synthetic prototype. It implements discovery/JWKS, RS256 signing, Authorization Code + PKCE S256, administrator-provisioned users, short-lived API access tokens, and rotating refresh tokens. The patient portal uses the provider through its same-origin Nginx route; the National Health Identity and Health Information Exchange APIs validate issuer, audience, signature and expiry, and apply role/NPI/organization checks when the OIDC overlay is enabled.

Configure OIDC_BOOTSTRAP_USERS in your untracked local .env, then start the OIDC-enabled stack:

    docker compose -f compose.yaml -f compose.oidc.yaml up --build -d oidc-provider national-patient-portal nadra-api interoperability-consumer health-identity-registry health-exchange-api business-registry-api education-registry-api balochistan-civil-api

Open http://localhost:8088 and sign in with the provisioned synthetic account. For the patient portal, the account must have PATIENT role and an NPI claim, and that NPI must have an authorized health-exchange identity crosswalk. Clinician accounts need CLINICIAN, actor_id and organization_id claims; registrar accounts need REGISTRAR. A login is not a substitute for patient consent, ownership enforcement, organization boundaries or X-Road member/service authorization.

The overlay enables OIDC enforcement for NADRA citizen/centre-staff routes, federal identity verification, National Health Identity, Health Information Exchange, federal Business Registry, education registry and Balochistan Civil Registry human-user authorization. Existing patient ownership, clinical consent, registrar jurisdiction, institution recognition, civil-registry local account status, and X-Road consumer identity checks remain in force. Public read-only provincial directories and X-Road transport trust remain in place. The provider also supports OAuth client_credentials for confidential services, currently exercised by the HIE provider route; remaining machine-to-machine adapters still need migration. See apps/federal/oidc-provider/README.md for configuration and the current scope. This is a synthetic development implementation, not a certified OIDC product or production identity system.


## Balochistan agency workflow sandboxes

Four separately deployable, synthetic-data-only service prototypes are documented in [Balochistan agency services](apps/provincial/balochistan/agency-services/README.md): court e-filing intake, Bar Council enrolment, land transfer intake and vehicle ownership transfer intake. Each has a separate API, database, staff credential and audit trail. They are not official portals and do not write to government records.


## Proposed inter-agency police-record exchange (synthetic only)

The proposed police domain covers FIA, NCCIA, Islamabad Police, and Balochistan Police. See the [OpenAPI contract](xroad/contracts/police-record-exchange.openapi.json), [draft access policy](xroad/policies/police-record-exchange-access.json), and [architecture baseline](docs/national-police-record-exchange.md). Each agency retains custody of its own records. Disclosure requests identify one exact FIR, officer, agency case, purpose, requested fields, and legal-authority reference; the source agency approves before protected details are returned. There is no person-wide search, fuzzy matching, bulk export, or direct database access. An FIR or allegation is not proof of guilt. All members are proposed placeholders; no agency has been onboarded and no live police data may be used.
