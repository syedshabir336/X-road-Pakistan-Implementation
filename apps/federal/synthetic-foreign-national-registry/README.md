# Synthetic Foreign National Registry — X-Road provider

**Synthetic-only.** This is a project-owned test authority, not FIA, DGIP, NADRA, the Ministry of Interior or a provincial government. It contains fictional records only and does not connect to any external system.

## Independent provider-owned datasets

- Passport identity assertions.
- Visa category, expiry and validity assertions.
- Fictional border entry/exit events.
- Province-specific foreigner-registration assertions.
- X-Road request audit events with caller, service, correlation ID, decision and timestamp.

The seeded fixture is deliberately fictional: passport `DEMO-VERIFIED` issued by `US`, linked visa `DEMO-VISA-001`, one fictional entry movement at KHI, and Sindh registration reference `DEMO-REGISTERED`. The provider stores keyed HMAC fingerprints for passport/visa/reference matching rather than plaintext identifiers.

## X-Road service contract

See [foreign-national-registry.openapi.json](../../../xroad/contracts/foreign-national-registry.openapi.json).

| Operation | Method and path |
|---|---|
| verifyPassport | POST `/api/v1/passports/verify` |
| verifyVisa | POST `/api/v1/visas/verify` |
| verifyProvincialRegistration | POST `/api/v1/provincial-registrations/verify` |
| listBorderMovements | GET `/api/v1/border-movements` |

The proposed provider member is `TEST/GOV/PK-DEMO-FOREIGN-REGISTRY/FOREIGN-NATIONALS`, hosted by SS3. The NHI consumer is `TEST/GOV/PK-DEMO-FEDERAL/HEALTH-IDENTITY`, routed through SS2.

## Trust boundary

The provider API has no host-published port and is attached only to the internal `foreign-registry-backend` network. The Nginx ingress is attached to the backend and X-Road networks; SS3 is attached only to the X-Road network. The ingress requires mutual TLS from SS3, forwards X-Road caller metadata, and injects a private token which the API checks in constant time. The API also applies an exact X-Road consumer allow-list and writes an audit event.

The private token is not an X-Road credential. It binds the authenticated Security Server-to-application hop. SS3 member registration, trust anchor, certificates, service publication, consumer ACL and end-to-end acceptance remain operator tasks.

## Run

Provision the certificates and secret described in [ingress setup](../../../deploy/xroad-foreign-registry-ingress/README.md), then follow [X-Road onboarding](../../../xroad/deployment/foreign-national-xroad-onboarding.md).

No official status or legal immigration decision is produced. Do not use this service to make clinical eligibility decisions or delay emergency care.
