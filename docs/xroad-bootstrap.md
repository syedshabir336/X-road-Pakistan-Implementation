# X-Road local bootstrap notes

This repository provisions a **test-only X-Road 7 topology**. Starting containers is not the same as establishing a working trust domain. An administrator must complete the following in the Central Server and Security Server UIs.

## Topology

- Central Server: `cs`
- Test CA (OCSP/TSA): `ca`
- `ss1`: management services and synthetic NADRA provider
- `ss2`: federal/agency consumer
- `ss3`: provincial service provider placeholder
- Synthetic NADRA API: `nadra-api:8000`, attached to both the app network and X-Road network
- PostgreSQL: app network only; not attached to the X-Road network

## Initial configuration sequence

1. Start the stack with `docker compose up -d`.
2. Wait for the Central Server and Security Server administration UIs to become ready.
3. Configure the Central Server's initial global configuration and test trust services using the NIIS X-Road 7 workshop guide.
4. Register member organizations/subsystems using clearly marked demo identifiers, for example `GOV/PK-DEMO-NADRA`, `GOV/PK-DEMO-FEDERAL`, and `GOV/PK-DEMO-SINDH`. These are illustrative local IDs, not real registrations.
5. Register each Security Server against the local Central Server and import the local test CA certificates as instructed by NIIS.
6. Add the NADRA demo subsystem as a service provider on SS1 and define the service description.
7. Configure the provider service endpoint to `http://pakgov-synthetic-nadra:8000` (or the appropriate API route) from the SS1 container. The API container is attached to `pakgov-xroad-network`; the database is deliberately not.
8. Add the consumer subsystem on SS2 and grant only the minimum required access to the published demo service.
9. Test through the consumer Security Server, not by calling the provider API directly, and inspect the X-Road message log/audit data.

## Service adapter note

The FastAPI service exposes JSON REST endpoints and OpenAPI at `/openapi.json`. Publish the required REST service in the X-Road Security Server using the service description and REST configuration supported by the deployed X-Road version. The current scaffold does not automatically register members, publish service descriptions, issue certificates, or configure ACLs. Those are explicit trust-domain administration steps.

## Important

- The test CA, sample passwords, and local container images are for development only.
- Do not expose admin ports or consumer ports beyond loopback on a developer workstation.
- Do not use real citizen data, real CNICs, production certificates, or government credentials.
- For a real ecosystem, the X-Road operator, member classes, registration authority, trust services, certificate policy, configuration signing, member governance, legal mandates, and production Security Server deployment must be formally established.
- The current compose topology uses X-Road 7.8.3 workshop-compatible image tags. Re-check NIIS release notes and workshop repository before upgrading image tags.
