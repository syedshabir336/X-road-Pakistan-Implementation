# X-Road local bootstrap notes

This repository provisions a **test-only X-Road 7 topology**. Starting containers is not the same as establishing a working trust domain. An administrator must complete the following in the Central Server and Security Server UIs.

## Topology

- Central Server: `cs`
- Test CA (OCSP/TSA): `ca`
- `ss1`: management services and synthetic NADRA provider
- `ss2`: federal/agency consumer
- `ss3`: Sindh provincial synthetic directory provider
- `ss5`: dedicated Balochistan civil-registration provider Security Server
- Synthetic NADRA API: `nadra-api:8000`, attached to both the app network and X-Road network
- PostgreSQL: app network only; not attached to the X-Road network
- Sindh directory API: `sindh-api:8000`, attached to the X-Road network and backed by its own persistent SQLite volume
- Punjab directory API: `punjab-api:8000`, attached to the X-Road network and backed by its own persistent SQLite volume
- KP directory API: `kp-api:8000`, attached to the X-Road network and backed by its own persistent SQLite volume
- Balochistan directory API: `balochistan-api:8000`, attached to the X-Road network and backed by its own persistent SQLite volume
- Balochistan civil registration API: `balochistan-civil-api:8000`, attached only to the dedicated internal SS5 backend network and backed by a separate persistent SQLite volume; no host port is published by default

## Initial configuration sequence

1. Start the stack with `docker compose up -d`.
2. Wait for the Central Server and Security Server administration UIs to become ready.
3. Configure the Central Server's initial global configuration and test trust services using the NIIS X-Road 7 workshop guide.
4. Create the local X-Road instance identifier `TEST` and register the demo members/subsystems used in this guide: NADRA member `TEST/GOV/PK-DEMO-NADRA` with subsystem `NADRA-REGISTRY`; federal member `TEST/GOV/PK-DEMO-FEDERAL` with subsystem `IDENTITY-PORTAL`; Sindh member `TEST/GOV/PK-DEMO-SINDH` with subsystem `PROVINCIAL-SERVICES`; and Balochistan member `TEST/GOV/PK-DEMO-BALOCHISTAN` with subsystem `CIVIL-REGISTRY`. These IDs are local-demo assumptions only. These are illustrative local IDs, not real registrations.
5. Register each Security Server against the local Central Server and import the local test CA certificates as instructed by NIIS.
6. Add the NADRA demo subsystem `TEST/GOV/PK-DEMO-NADRA/NADRA-REGISTRY` as a service provider on SS1.
7. In SS1, add a REST service using **OpenAPI 3 Description** URL `http://pakgov-synthetic-nadra:8000/xroad/openapi.json` and service code `SyntheticNADRA`. The OpenAPI `servers.url` points to `http://pakgov-synthetic-nadra:8000`. Enable the imported service and confirm that `POST /api/v1/identity/verify` appears as an endpoint. The API container is attached to `pakgov-xroad-network`; the database is deliberately not.
8. Add/register the consumer subsystem `TEST/GOV/PK-DEMO-FEDERAL/IDENTITY-PORTAL` on SS2. On SS1, grant this consumer access to the `POST /api/v1/identity/verify` endpoint only, then enable/approve the access right as required by the Central Server configuration.
9. On SS3, add the Sindh demo subsystem `TEST/GOV/PK-DEMO-SINDH/PROVINCIAL-SERVICES` as a provider. Import the REST service using OpenAPI 3 Description URL `http://pakgov-synthetic-sindh:8000/xroad/openapi.json` and service code `SindhDirectory`. The OpenAPI server points to `http://pakgov-synthetic-sindh:8000`. Enable the imported district-directory operations. This provider has its own database volume and does not share the NADRA database.
10. From the federal consumer container, invoke the SS2 client-proxy URL. For the demo IDs and service code above, the URL is `http://pakgov-xroad-ss2:8080/r1/TEST/GOV/PK-DEMO-NADRA/NADRA-REGISTRY/SyntheticNADRA/api/v1/identity/verify`. The `X-Road-Client` header must be `TEST/GOV/PK-DEMO-FEDERAL/IDENTITY-PORTAL`. Test through SS2, not by calling the provider API directly, and inspect the X-Road message log/audit data.

## Sindh provincial provider

The independent Sindh directory API is exposed locally at `http://localhost:8200` (Swagger UI: `/docs`). It contains fictional directory entries only and does not represent an official government directory.

- List entries: `GET /api/v1/sindh/districts`
- Filter by division: `GET /api/v1/sindh/districts?division=Karachi`
- Retrieve one entry: `GET /api/v1/sindh/districts/SD-SYN-KHI-CENTRAL`
- Provider OpenAPI for SS3: `GET /xroad/openapi.json`

Its database is persisted separately in the `sindh-data` Docker volume. The container joins the X-Road network, but it is not yet registered with the Central Server and no X-Road trust or access rights are created automatically.

## Punjab provincial provider

The independent Punjab directory API is exposed locally at `http://localhost:8300` (Swagger UI: `/docs`). It contains fictional directory entries only.

- List entries: `GET /api/v1/punjab/districts`
- Filter by division: `GET /api/v1/punjab/districts?division=Lahore`
- Retrieve one entry: `GET /api/v1/punjab/districts/PB-SYN-LHR`
- Provider OpenAPI for a future X-Road provider Security Server: `GET /xroad/openapi.json`

Suggested local member/subsystem: `TEST/GOV/PK-DEMO-PUNJAB/PROVINCIAL-SERVICES`, service code `PunjabDirectory`. The provider is network-attached but is not automatically registered with the Central Server; create the member, register the Security Server, import the OpenAPI descriptor and grant consumer access manually. Its database is isolated in the `punjab-data` volume.

## KP provincial provider

The independent KP directory API is exposed locally at `http://localhost:8400` (Swagger UI: `/docs`). It contains fictional directory entries only and does not represent an official government directory.

- List entries: `GET /api/v1/kp/districts`
- Filter by division: `GET /api/v1/kp/districts?division=Peshawar`
- Retrieve one entry: `GET /api/v1/kp/districts/KP-SYN-PES`
- Provider OpenAPI for a future X-Road provider Security Server: `GET /xroad/openapi.json`

Suggested local member/subsystem: `TEST/GOV/PK-DEMO-KP/PROVINCIAL-SERVICES`, service code `KPDirectory`. The provider is attached to the X-Road network but is not registered with the Central Server. The current compose topology does not provision a dedicated KP Security Server; allocate a separate Security Server (for example, a future SS4) and complete member registration, service import, certificate setup, and consumer access rights before attempting X-Road calls. Its database is isolated in the `kp-data` volume.

## Balochistan provincial provider

The independent Balochistan directory API is exposed locally at `http://localhost:8500` (Swagger UI: `/docs`). It contains fictional, explicitly demo-labelled directory fixtures only; it is not an official district register and is not connected to Balochistan Government systems.

- List entries: `GET /api/v1/balochistan/districts`
- Filter by division: `GET /api/v1/balochistan/districts?division=Makran`
- Retrieve one entry: `GET /api/v1/balochistan/districts/BA-SYN-QTA`
- Provider OpenAPI: `GET /xroad/openapi.json`

Suggested local member/subsystem: `TEST/GOV/PK-DEMO-BALOCHISTAN/PROVINCIAL-SERVICES`, service code `BalochistanDirectory`. The provider is attached to the X-Road network but is not registered with the Central Server. The current compose topology does not provision a dedicated Balochistan Security Server; allocate a separate Security Server (for example, a future SS5) and complete member registration, certificate setup, service import, and consumer access rights manually before attempting X-Road calls. Its database is isolated in the `balochistan-data` volume.

## Balochistan local-government civil registration

The synthetic civil-registration demonstrator is not exposed on the host in the default Compose deployment. For local-only API/Swagger exploration, use `docker compose -f compose.yaml -f compose.dev.yaml up -d --build balochistan-civil-api`; then it is available at `http://localhost:8600` (Swagger UI: `/docs`). The development override disables the X-Road header requirement and must never be used outside a developer workstation. It supports the three event types `BIRTH`, `DEATH`, and `MARRIAGE`. Applications start as `SUBMITTED`, can move through `UNDER_REVIEW`, `APPROVED` or `REJECTED`, and can receive a demo-only `CERTIFICATE_ISSUED` status after approval. Each status change is recorded in a workflow history.

- List local-government offices by type/district: `GET /api/v1/balochistan/local-government-offices?office_type=MUNICIPAL_CORPORATION`
- Submit an application: `POST /api/v1/balochistan/civil-registrations`
- List/filter applications: `GET /api/v1/balochistan/civil-registrations?event_type=BIRTH&local_government_code=LG-DEMO-QTA`
- Retrieve an application: `GET /api/v1/balochistan/civil-registrations/{registration_id}`
- Progress workflow: `POST /api/v1/balochistan/civil-registrations/{registration_id}/workflow`
- Read status history: `GET /api/v1/balochistan/civil-registrations/{registration_id}/history`
- OpenAPI descriptor for later X-Road import: `GET /xroad/openapi.json`

Suggested local subsystem: `TEST/GOV/PK-DEMO-BALOCHISTAN/CIVIL-REGISTRY`, under the illustrative Balochistan demo member `TEST/GOV/PK-DEMO-BALOCHISTAN`. Suggested service code: `BalochistanCivilRegistry`. It can be hosted on the same future Balochistan provider Security Server (suggested SS5) as the directory subsystem, once that server and subsystem have been registered. Import the OpenAPI descriptor from `http://pakgov-balochistan-civil:8000/xroad/openapi.json`; its server URL is `http://pakgov-balochistan-civil:8000`.

The jurisdiction directory currently seeds one clearly labelled synthetic example for each proposed category (Municipal Corporation, Municipal Committee, Town Committee and District Council); these are software fixtures, not an authoritative statement of the current legal local-government structure or a complete list of offices. Registration submission accepts the `local_government_code` from this directory, rejects unknown codes, and derives the stored office name, district and town fields from the matching directory entry. The ORM model also declares a foreign-key relationship to the office table. This is data-integrity validation, not a substitute for authenticated role- and jurisdiction-based authorisation. The civil-registration API has its own `balochistan-civil-data` volume. No official local-government master data has been loaded. All applications and generated certificate numbers are synthetic. The registration, record, history and workflow routes require `Authorization: Bearer <token>`. Accounts are stored in the civil-registry database and initially imported (once per username) from `BALOCHISTAN_CIVIL_BOOTSTRAP_USERS`; see [the civil-registry administration guide](balochistan-civil-database.md). Roles are database-backed, may be multi-valued, and are checked with district/office scope. Deactivation and role changes take effect immediately. This is a synthetic demonstrator, not production identity management.

X-Road caller authorization is a separate layer. The API requires the `X-Road-Client` header by default and checks it against `BALOCHISTAN_CIVIL_XROAD_ALLOWED_CLIENTS`. The secure default is `BALOCHISTAN_CIVIL_REQUIRE_XROAD_CLIENT=true`; an empty allowlist rejects every caller. Example for the illustrative federal consumer:

```dotenv
BALOCHISTAN_CIVIL_REQUIRE_XROAD_CLIENT=true
BALOCHISTAN_CIVIL_XROAD_ALLOWED_CLIENTS=TEST/GOV/PK-DEMO-FEDERAL/IDENTITY-PORTAL
```

The provider Security Server's own service and endpoint access-right configuration remains authoritative; the application allowlist is an additional deny-by-default check, not a replacement for SS5 ACLs. Protected operations also require the separate civil-registry bearer token. The OpenAPI description marks that requirement and the X-Road client header. The directory lookup is read-only and does not require an application bearer token, but it is still subject to SS5 service ACLs and the optional application allowlist.

Compose attaches the civil API and SS5 to a dedicated internal backend network; other X-Road Security Servers and provider containers are not members of that network. The default Compose configuration publishes no host port for the civil API and requires an approved X-Road consumer identity. The separate `compose.dev.yaml` override publishes `127.0.0.1:8600` and disables that requirement only for isolated local Swagger exploration; never use it in shared, staging or production environments. Never treat a caller-supplied `X-Road-Client` header on a directly exposed service as proof of identity. The Security Server validates the X-Road message and the consumer subsystem before forwarding it.

### Dedicated Balochistan provider Security Server (SS5)

The Compose stack now provisions a separate SS5 for the Balochistan civil-registration subsystem. This is an integration-ready local topology, not a completed trust registration. SS5 administration UI is exposed only on loopback at `https://localhost:5000`; its client-proxy port is `http://localhost:5080` and service-proxy TLS port is `https://localhost:5443`. Inside the Docker network, the client proxy is `http://pakgov-xroad-ss5:8080`.

Assumed identifiers for this isolated TEST instance:

| Purpose | Identifier |
|---|---|
| X-Road instance | `TEST` |
| Balochistan member | `TEST/GOV/PK-DEMO-BALOCHISTAN` |
| Provider subsystem | `TEST/GOV/PK-DEMO-BALOCHISTAN/CIVIL-REGISTRY` |
| Provider Security Server | `TEST/SS/PK-DEMO-BALOCHISTAN/SS5` |
| Service code | `BalochistanCivilRegistry` |

These identifiers are proposed local test values, not official Government of Balochistan identities.

After starting the stack:

1. Start the civil API and SS5: `docker compose up -d --build balochistan-civil-api ss5`. The default deployment keeps the API host port unpublished and requires the X-Road client header. Confirm the API is healthy with `docker compose ps`.
2. Open `https://localhost:5000` and complete the SS5 initialisation using the local TEST instance configuration anchor downloaded from the Central Server. Do not use the sample PIN or test CA outside this isolated environment.
3. In the Central Server, create/register the illustrative Balochistan member and the `CIVIL-REGISTRY` subsystem. In SS5, add the member as the Security Server owner, configure its member signing certificate, and add the subsystem as an SS client.
4. Register SS5 with the Central Server using server identifier `TEST/SS/PK-DEMO-BALOCHISTAN/SS5`. Submit the client-registration request for `TEST/GOV/PK-DEMO-BALOCHISTAN/CIVIL-REGISTRY` and have the Central Server registration officer approve both requests. Wait until the subsystem shows **Registered** in SS5; the Security Server's client status must be registered before it can exchange messages.
5. Configure the SS5 authentication certificate using a CA approved in the TEST instance global configuration. Complete the relevant registration request and Central Server approval. A subsystem uses its member's signing certificate; the subsystem itself does not receive a separate signing certificate.
6. In SS5, select the registered `CIVIL-REGISTRY` client, add a REST service using **OpenAPI 3 Description** URL `http://pakgov-balochistan-civil:8000/xroad/openapi.json`, and service code `BalochistanCivilRegistry`. The descriptor maps to `http://pakgov-balochistan-civil:8000`. Enable the service only after confirming the target address and endpoint list.
7. Grant access rights only to specifically approved consumer subsystems and only to the required endpoints. For the first test, grant only the read-only `GET /api/v1/balochistan/local-government-offices` endpoint. Add further endpoints only when their application bearer-token and jurisdiction controls have been tested. In `.env`, set `BALOCHISTAN_CIVIL_REQUIRE_XROAD_CLIENT=true` and `BALOCHISTAN_CIVIL_XROAD_ALLOWED_CLIENTS` to the exact comma-separated registered consumer subsystem IDs. For example, `TEST/GOV/PK-DEMO-FEDERAL/IDENTITY-PORTAL`. The API checks this allowlist as a second control; SS5 endpoint ACLs remain authoritative.
8. From a registered consumer Security Server, call `/r1/TEST/GOV/PK-DEMO-BALOCHISTAN/CIVIL-REGISTRY/BalochistanCivilRegistry/api/v1/balochistan/local-government-offices` and set `X-Road-Client` to the consumer's registered member/subsystem identifier. The service proxy maps the request to the internal API URL. For protected civil-registration operations, pass the configured synthetic `Authorization: Bearer <token>` header and verify that the API returns the expected authentication and jurisdiction result. The service descriptor exposes the bearer scheme for protected operations and does not claim that X-Road transport identity is a human user identity.
9. Confirm the request in both consumer and provider message logs, including X-Road request identifiers and the exact endpoint. A successful HTTP response alone is not proof that Central Server registration, access-right approval, or certificate trust is complete.

### Live positive/negative consumer ACL acceptance test

The repository includes `scripts/smoke-test-balochistan-xroad-acl.sh`. It calls the same read-only office-directory endpoint through two different consumer Security Servers and requires:
- the approved SS2 consumer to receive a 2xx response;
- a registered but unapproved SS3 consumer to receive HTTP 403.

Before running it, complete the real Central Server/SS2/SS3/SS5 registrations and certificate setup. Register a separate test member/subsystem on SS3 (for example, `TEST/GOV/PK-DEMO-UNAPPROVED/TEST-CLIENT`) and ensure it is otherwise healthy and able to use the X-Road client proxy. Do not grant this subsystem access to the Balochistan service on SS5. On SS5, grant only the federal subsystem access to the directory endpoint. Set the application allowlist to the approved consumer only:

```dotenv
BALOCHISTAN_CIVIL_REQUIRE_XROAD_CLIENT=true
BALOCHISTAN_CIVIL_XROAD_ALLOWED_CLIENTS=TEST/GOV/PK-DEMO-FEDERAL/IDENTITY-PORTAL
```

Run the script from the repository root on the Docker host:

```bash
export XROAD_APPROVED_OFFICE_URL='http://localhost:2080/r1/TEST/GOV/PK-DEMO-BALOCHISTAN/CIVIL-REGISTRY/BalochistanCivilRegistry/api/v1/balochistan/local-government-offices'
export XROAD_APPROVED_CLIENT_ID='TEST/GOV/PK-DEMO-FEDERAL/IDENTITY-PORTAL'
export XROAD_DENIED_OFFICE_URL='http://localhost:3080/r1/TEST/GOV/PK-DEMO-BALOCHISTAN/CIVIL-REGISTRY/BalochistanCivilRegistry/api/v1/balochistan/local-government-offices'
export XROAD_DENIED_CLIENT_ID='TEST/GOV/PK-DEMO-UNAPPROVED/TEST-CLIENT'
bash scripts/smoke-test-balochistan-xroad-acl.sh
```

The denied consumer must be registered and its Security Server must be trusted and operational; otherwise a connection or registration failure could be mistaken for an ACL rejection. The script deliberately requires HTTP 403 for the negative case and fails on other errors. Review SS2 and SS5 message logs to confirm the positive request and the explicit access-denied event. This is a live operator-run acceptance test, not something CI can prove without a configured X-Road trust domain.

Important security boundary: the API's current environment-mapped opaque bearer tokens are a demo mechanism, not an identity provider. X-Road transports and audits inter-system messages; it does not replace user authentication or legal authorisation inside the civil registry. Before production, replace these demo tokens with a supported identity and authorisation design, establish authenticated user context and purpose limitation, and confirm how user identity is conveyed and audited. Never rely on a caller-supplied `X-Road-UserId` as proof of identity.

The civil API and SS5 share a dedicated internal backend network; other Security Servers and provider containers do not have direct network access to the civil API. The default Compose configuration publishes no host port for the civil API. Direct localhost access is available only through the explicitly named `compose.dev.yaml` override, which disables the X-Road header requirement and is strictly for isolated developer testing. The service is now wired into the local Compose network through SS5, but it is **not automatically registered with the Central Server**. Member approval, Security Server registration, certificates, service import/enablement, and consumer ACL approval are administrative actions that must be completed in the running trust domain.

## Federal consumer integration

The backend includes a separate consumer-facing route:

- Local provider verification: `POST http://localhost:8000/api/v1/identity/verify`
- Federal consumer verification: `POST http://localhost:8100/api/v1/federal/identity/verify`

The federal route calls the configured X-Road REST endpoint using the standard `X-Road-Client` header. It is disabled until both environment variables are set:
The federal consumer transport applies additional client-side safeguards: only absolute HTTP(S) service URLs are accepted; URL user-info and fragments are rejected; redirects and environment-configured proxies are disabled; TLS certificate verification remains enabled; and a private CA trust bundle can be supplied with `XROAD_CA_BUNDLE=/path/to/ca-bundle.pem`. The `X-Road-Client` header is always set from `XROAD_CLIENT_ID` and cannot be overridden by per-request headers. Install the appropriate CA trust bundle in the federal API container before setting this variable. Do not disable TLS verification or point the consumer directly at a provider API.


- `XROAD_CLIENT_ID`: registered consumer member/subsystem identifier, e.g. `TEST/GOV/PK-DEMO-FEDERAL/IDENTITY-PORTAL`.
- `XROAD_NADRA_VERIFY_URL`: complete SS2 client-proxy URL. With the demo identifiers and service code in this guide, it is `http://pakgov-xroad-ss2:8080/r1/TEST/GOV/PK-DEMO-NADRA/NADRA-REGISTRY/SyntheticNADRA/api/v1/identity/verify`. If you choose different identifiers, update every URL/header segment accordingly.

Set values in `.env`, then run `docker compose up -d --build federal-api`. The route returns HTTP 503 before configuration and HTTP 502 on an upstream/security-server failure. It never falls back to direct database access. Check `GET http://localhost:8100/api/v1/federal/xroad/status` to see whether both settings are present; this endpoint does not expose the configured URL or client identifier and does not claim that the Security Server is reachable. Both API containers also expose `GET /health/ready`, which checks database connectivity. Compose uses this readiness endpoint as the API container healthcheck.

Example request body:

```json
{"cnic": "00000-0000000-0"}
```

The federal consumer workload runs on the X-Road network and should reach SS2 through its client-proxy interface. Do not point it directly at the provider API when testing X-Road routing, authentication, and auditability.

### Federal consumer: Balochistan office directory

The federal consumer API can query the Balochistan provider through SS2 without connecting directly to the provider API.

Configure `XROAD_CLIENT_ID` as the registered federal consumer subsystem and `XROAD_BALOCHISTAN_OFFICES_URL` as the SS2 client-proxy URL:

```dotenv
XROAD_CLIENT_ID=TEST/GOV/PK-DEMO-FEDERAL/IDENTITY-PORTAL
XROAD_BALOCHISTAN_OFFICES_URL=http://pakgov-xroad-ss2:8080/r1/TEST/GOV/PK-DEMO-BALOCHISTAN/CIVIL-REGISTRY/BalochistanCivilRegistry/api/v1/balochistan/local-government-offices
```

Rebuild the consumer and call:

```bash
docker compose up -d --build federal-api
curl 'http://localhost:8100/api/v1/federal/balochistan/local-government-offices?district_code=BA-SYN-QTA'
curl http://localhost:8100/api/v1/federal/balochistan/xroad/status
```

The consumer sends the standard `X-Road-Client` header and optional directory filters through SS2. The status route reports only whether settings are present; it does not prove that SS2 is registered, reachable, trusted, or authorised. A successful call requires the federal subsystem to be registered, the provider service to be enabled, SS5 to grant that subsystem access to the directory endpoint, and the provider application allowlist to include the same exact subsystem identifier.

## Service adapter note

The FastAPI service exposes JSON REST endpoints and OpenAPI at `/openapi.json`. Publish the required REST service in the X-Road Security Server using the service description and REST configuration supported by the deployed X-Road version. The current scaffold does not automatically register members, publish service descriptions, issue certificates, or configure ACLs. Those are explicit trust-domain administration steps.

## Important

- The test CA, sample passwords, and local container images are for development only.
- Do not expose admin ports or consumer ports beyond loopback on a developer workstation.
- Do not use real citizen data, real CNICs, production certificates, or government credentials.
- For a real ecosystem, the X-Road operator, member classes, registration authority, trust services, certificate policy, configuration signing, member governance, legal mandates, and production Security Server deployment must be formally established.
- The current compose topology uses X-Road 7.8.3 workshop-compatible image tags. Re-check NIIS release notes and workshop repository before upgrading image tags.


For the current NADRA integration boundary, consumer configuration, and production onboarding checklist, see [NADRA identity integration: production readiness](nadra-production-readiness.md).


## National education registry provider (SS1)

The education registry API is already attached to `pakgov-xroad-network` in Compose. It exposes a deliberately narrow X-Road OpenAPI 3 contract for public credential verification; student history, enrollment, issuance, revocation, IBCC applications, and HEC administration are not published through this service description.

- Provider subsystem: `TEST/GOV/PK-DEMO-FEDERAL/EDUCATION-REGISTRY`
- Consumer subsystem example: `TEST/GOV/PK-DEMO-FEDERAL/IDENTITY-PORTAL` (or another explicitly approved consumer)
- Service code: `EducationRegistry`
- Provider container/service URL: `http://pakgov-synthetic-education-registry:8000`
- OpenAPI import URL in SS1: `http://pakgov-synthetic-education-registry:8000/xroad/openapi.json`
- Published operation: `GET /api/v1/education/credentials/{credential_id}/public-verification`
- Local-only API/Swagger: `http://localhost:8800/docs`

Configuration sequence:

1. Start the registry with `docker compose up -d --build education-registry-api`; confirm `http://localhost:8800/health` returns `status: ok`.
2. Register the provider subsystem above on SS1 and complete the normal Central Server member approval, Security Server registration, trust-anchor, authentication-certificate, and global-configuration steps.
3. In SS1, add the `EDUCATION-REGISTRY` subsystem as a REST service provider. Import the OpenAPI 3 description from the internal URL above using service code `EducationRegistry`, then enable the service.
4. Grant only the required consumer subsystem access to the public-verification GET operation. Do not publish the private registry routes or grant broad access by default.
5. Ensure the consumer subsystem is registered on SS2 and the provider access right is approved. Check the SS1/SS2 message logs.
6. Call the service through SS2 client proxy, not by calling port 8800 directly:

```bash
curl -i \
  -H "X-Road-Client: TEST/GOV/PK-DEMO-FEDERAL/IDENTITY-PORTAL" \
  "http://localhost:2080/r1/TEST/GOV/PK-DEMO-FEDERAL/EDUCATION-REGISTRY/EducationRegistry/api/v1/education/credentials/SYNTHETIC-CREDENTIAL-ID/public-verification"
```

The credential identifier above is a placeholder; use a credential created in the synthetic registry. The public response intentionally excludes `student_ref`, identity references, enrollment history, and other student data. The route is public at the application layer; X-Road member authentication and provider ACLs are the inter-organisational access boundary. The existing bearer-key authentication remains required for private registry operations and is not bypassed by X-Road.

This wiring does **not** automatically register the subsystem, import the service, install certificates, or approve consumer ACLs. Those steps must be completed in the running X-Road administration interfaces. The test topology and identifiers are fictional and not a national trust domain.


### HEC officer portal

The HEC administration frontend is served directly by the education registry at `http://localhost:8800/hec/` after the registry container is running. It uses HEC-role bearer authentication against the registry API. It is intentionally **not** included in the X-Road service description: X-Road publishes only the public credential-verification operation. Do not expose the officer portal or its administrative APIs as a broadly accessible X-Road service. See [`apps/federal/education-registry/README.md`](../apps/federal/education-registry/README.md) for portal functions and limitations.
