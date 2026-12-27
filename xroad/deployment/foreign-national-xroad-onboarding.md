# Synthetic foreign-national services — X-Road onboarding

## Proposed members

- Provider: `TEST:GOV:PK-DEMO-FOREIGN-REGISTRY:FOREIGN-NATIONALS`
- Consumer: `TEST:GOV:PK-DEMO-FEDERAL:HEALTH-IDENTITY`
- Provider service code: `ForeignNationalRegistry`
- Security Server provider: SS3 (dedicated to this synthetic provider).
- Security Server consumer: SS2 (federal consumer).

All identifiers are placeholders for the local X-Road test instance. They are not registered members or official government identifiers.

## Provider services

Import `xroad/contracts/foreign-national-registry.openapi.json` into the provider Security Server and publish these operations:

- `verifyPassport`
- `verifyVisa`
- `verifyProvincialRegistration`
- `listBorderMovements`

Provider backend: `http://foreign-national-registry-api:8000` on the private X-Road development network. It has no published host port. Configure the Security Server provider service URL using the provider's supported REST adapter and only expose the provider API through that Security Server path in a hardened deployment.

## Consumer routing

Configure the health identity service to call the SS2 client proxy, never the provider backend directly:

- `http://ss2:8080/r1/TEST/GOV/PK-DEMO-FOREIGN-REGISTRY/FOREIGN-NATIONALS/ForeignNationalRegistry/api/v1/passports/verify`
- `http://ss2:8080/r1/TEST/GOV/PK-DEMO-FOREIGN-REGISTRY/FOREIGN-NATIONALS/ForeignNationalRegistry/api/v1/visas/verify`
- `http://ss2:8080/r1/TEST/GOV/PK-DEMO-FOREIGN-REGISTRY/FOREIGN-NATIONALS/ForeignNationalRegistry/api/v1/provincial-registrations/verify`

The consumer sends its own X-Road client identifier and a correlation ID. The Security Server provides the transport identity and message integrity. Provider-side caller allow-list is an additional application control, not a substitute for Security Server registration, certificates and service ACLs.

## Local synthetic fixture

The provider seeds a fictional US passport `DEMO-VERIFIED`, a linked `DEMO-VISA-001`, one fictional entry movement at KHI, and one Sindh registration `DEMO-REGISTERED`. The fixture has no connection to a real traveller or government record.

## Operator activation gates

Start the Central Server, test CA, SS2 and SS3; register the proposed members and subsystems; import the provider service description; establish trust anchors and certificates; publish the service; configure the SS2 consumer ACL; then execute the end-to-end acceptance tests. A running container or configured URL alone is not evidence of X-Road connectivity.

No FIA, NADRA, DGIP, Ministry of Interior or provincial authority integration is used or implied.
