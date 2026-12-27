# Synthetic Foreign National Registry — X-Road provider

**Synthetic-only.** This is a project-owned test authority, not FIA, DGIP, NADRA, the Ministry of Interior or a provincial government. It contains fictional records only and does not connect to any external system.

## Independent provider-owned datasets

- Passport identity assertions.
- Visa category, expiry and validity assertions.
- Province-specific foreigner-registration assertions.
- X-Road request audit events with caller, service, correlation ID, decision and timestamp.

The seeded fixture is deliberately fictional: passport `DEMO-VERIFIED` issued by `US`, linked valid visa `DEMO-VISA-001`, expired visa `DEMO-VISA-002`, and Sindh registration reference `DEMO-REGISTERED`. The provider stores keyed HMAC fingerprints for passport/visa/reference matching rather than plaintext identifiers.


## Native registry operations

The provider now owns a synthetic foreign-national record lifecycle in addition to its X-Road verification API. These officer-facing operations are authenticated by first-party OIDC access tokens; the X-Road verification routes remain behind the separate mTLS ingress and exact consumer allow-list.

| Operation | Endpoint | Required OIDC role |
|---|---|---|
| Register a foreign-national record | `POST /api/v1/registry/persons` | `FOREIGN_REGISTRY_OFFICER` |
| Suspend or reinstate a foreign-national record | `POST /api/v1/registry/persons/{person_ref}/status` | `FOREIGN_REGISTRY_OFFICER` |
| View an authorized record and its passport, visa and provincial history | `GET /api/v1/registry/persons/{person_ref}` | Registry officer, immigration officer, provincial registration officer or auditor |
| Record a passport against a person | `POST /api/v1/registry/persons/{person_ref}/passports` | `FOREIGN_REGISTRY_OFFICER` |
| Suspend, reinstate or revoke a passport | `POST /api/v1/registry/persons/{person_ref}/passports/status` | `FOREIGN_REGISTRY_OFFICER` |
| Submit a visa case | `POST /api/v1/registry/visa-cases` | `IMMIGRATION_OFFICER` |
| List and filter visa cases | `GET /api/v1/registry/visa-cases` | Immigration officer, registry officer or auditor |
| Approve or reject a visa case with reasons | `POST /api/v1/registry/visa-cases/{case_id}/decision` | `IMMIGRATION_OFFICER` |
| Register a provincial foreigner registration | `POST /api/v1/registry/provincial-registrations` | `PROVINCIAL_REGISTRATION_OFFICER` |
| Suspend, reinstate or close a provincial registration | `POST /api/v1/registry/provincial-registrations/{registration_ref}/status` | Provincial registration officer or registry officer |
| Read the registry audit trail | `GET /api/v1/registry/audit` | Registry auditor or registry officer |

New native passport identifiers must use the reserved synthetic `SYN-PASSPORT-` format. The verification API also accepts the existing fictional `DEMO-` fixtures. No real passport number is stored: passport identifiers are matched through keyed HMAC fingerprints. Person names and dates of birth in this demonstrator are synthetic test data only.

Visa cases begin in `PENDING`; only an immigration officer can record a reasoned `APPROVED` or `REJECTED` decision. A visa cannot be approved beyond the linked passport expiry. Provincial registration status is independently managed and its validity dates are checked by the X-Road verification operation. Person suspension, passport suspension/revocation and provincial suspension/closure are reflected in subsequent verification responses. Reinstating a person does not change the independent status of any passport, visa case or provincial registration; each linked record retains its own lifecycle state. All registry changes and authorized record views are audited.

## First-party officer authentication

The OIDC Compose overlay connects the provider API to the first-party OIDC provider on the private `foreign-registry-backend` network. The officer API validates RS256 signatures, issuer, audience, token expiry, active session and the signed `foreign_registry_role` claim. The OIDC provider's default MFA-required role list includes all four registry roles.

Configure a confidential introspection client for this API and set `FOREIGN_REGISTRY_API_INTROSPECTION_CLIENT_ID` and `FOREIGN_REGISTRY_API_INTROSPECTION_CLIENT_SECRET`. Create the client once inside the OIDC provider; it prints the generated secret only once:

```bash
docker compose -f compose.yaml -f compose.oidc.yaml exec oidc-provider \
  python -m app.admin create-client \
  --client-id foreign-registry-api-introspector \
  --roles API_INTROSPECTOR
```

Store the printed secret in the matching `.env` variable, then restart the registry API. Provision officer accounts in the first-party identity store with a matching role in both `roles` and `foreign_registry_role`; for example:

```bash
docker compose -f compose.yaml -f compose.oidc.yaml exec oidc-provider \
  python -m app.admin create-user \
  --username immigration-officer-001 \
  --display-name "Synthetic Immigration Officer" \
  --roles IMMIGRATION_OFFICER \
  --claims '{"foreign_registry_role":"IMMIGRATION_OFFICER","actor_id":"immigration-officer-001"}'
```

Privileged accounts must complete the provider's administrator-controlled MFA enrollment before they can sign in. This is an API workflow; a dedicated officer user interface and end-user account recovery are separate follow-up work.

## X-Road service contract

See [foreign-national-registry.openapi.json](../../../xroad/contracts/foreign-national-registry.openapi.json).

| Operation | Method and path |
|---|---|
| verifyPassport | POST `/api/v1/passports/verify` |
| verifyVisa | POST `/api/v1/visas/verify` |
| verifyProvincialRegistration | POST `/api/v1/provincial-registrations/verify` |

The proposed provider member is `TEST/GOV/PK-DEMO-FOREIGN-REGISTRY/FOREIGN-NATIONALS`, hosted by SS3. The NHI consumer is `TEST/GOV/PK-DEMO-FEDERAL/HEALTH-IDENTITY`, routed through SS2.

## Trust boundary

The provider API has no host-published port and is attached only to the internal `foreign-registry-backend` network. The Nginx ingress is attached to the backend and X-Road networks; SS3 is attached only to the X-Road network. The ingress requires mutual TLS from SS3, forwards X-Road caller metadata, and injects a private token which the API checks in constant time. The API also applies an exact X-Road consumer allow-list and writes an audit event.

The private token is not an X-Road credential. It binds the authenticated Security Server-to-application hop. SS3 member registration, trust anchor, certificates, service publication, consumer ACL and end-to-end acceptance remain operator tasks.

## PostgreSQL database

PostgreSQL is the only supported database for this service. The Compose stack provisions PostgreSQL 16 and connects the registry API over the private `foreign-registry-backend` network. The API refuses to start if `FOREIGN_REGISTRY_DATABASE_URL` is missing or is not a PostgreSQL URL.

For Compose, the connection URL is assembled from `POSTGRES_DB`, `POSTGRES_USER` and `POSTGRES_PASSWORD` (defaults are for local synthetic development only). For a standalone run, install the pinned requirements and set `FOREIGN_REGISTRY_DATABASE_URL` to a PostgreSQL connection URL.

The registry schema is initialized in PostgreSQL at startup. All registry data, audit events and synthetic seed assertions are stored in PostgreSQL; there is no SQLite backend or SQLite data directory. Keep the database on a private network, use TLS where traffic crosses hosts, and provision credentials through deployment secrets rather than committing them to `.env` files.

## Run

Provision the certificates and secret described in [ingress setup](../../../deploy/xroad-foreign-registry-ingress/README.md), then follow [X-Road onboarding](../../../xroad/deployment/foreign-national-xroad-onboarding.md).

No official status or legal immigration decision is produced. Do not use this service to make clinical eligibility decisions or delay emergency care.
