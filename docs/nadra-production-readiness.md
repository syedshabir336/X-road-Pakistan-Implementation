# NADRA identity integration: production readiness

## Current implementation boundary

The repository's `nadra-api` is a **synthetic identity provider** seeded with fictional citizens. Its `/api/v1/identity/verify` endpoint checks only that local demonstration dataset. A successful result is not a NADRA verification, does not prove that the caller controls the identity, and must never be used to approve a real applicant, recover an account, or make a statutory decision.

The federal consumer's `/api/v1/federal/identity/verify` route sends requests through the configured X-Road client Security Server. The current route is wired to the synthetic provider contract. A configured URL or successful synthetic response does not establish a live NADRA connection.

## Consumer configuration

Set these values in the deployment secret/configuration store, not in source control:

- `XROAD_CLIENT_ID`: the exact registered X-Road member/subsystem identifier for the federal consumer.
- `XROAD_NADRA_VERIFY_URL`: the exact service URL exposed by the consumer Security Server after the NADRA service has been published and the consumer has been granted access.
- `XROAD_CA_BUNDLE`: optional path to the approved private CA bundle when the client-proxy TLS endpoint uses a private trust chain. Certificate verification remains enabled.
- `XROAD_TIMEOUT_SECONDS`: optional request timeout from 1 to 60 seconds; defaults to 10.

The client disables environment-proxy discovery and redirects, validates the configured URL and consumer ID, uses TLS verification, and adds a generated `X-Request-ID` for request correlation. The correlation ID is not an authentication credential.

## Required steps for a genuine NADRA connection

1. Obtain written authorisation, the approved NADRA service specification, data-sharing purpose, legal basis, permitted fields, retention rules, and operational support contacts.
2. Register the actual provider and consumer members/subsystems in the intended X-Road trust domain. Install and validate approved trust anchors and authentication/signing certificates.
3. Have the provider publish the approved service description and REST mapping. Have the provider administrator grant the consumer subsystem only the required service ACL.
4. Configure the exact client-proxy service URL from the deployed Security Server; do not guess the REST path or call the provider API directly.
5. Implement the official NADRA request/response contract and error semantics. Confirm whether the service supports consent evidence, challenge/OTP or biometric proof-of-possession, identity status, revocation, and transaction references. Do not infer these capabilities from a CNIC lookup.
6. Run end-to-end tests through the consumer Security Server and confirm the X-Road message log, certificate identity, provider-side audit trail, timeout/error handling, and data minimisation.
7. Obtain security, privacy, legal, and NADRA/provider acceptance before enabling real-person traffic.

## Applicant-account security rule

A CNIC string, a match in the synthetic dataset, an email address, or a caller-supplied `applicant_reference` is not authentication. A real applicant account must be bound to an identity only after the approved provider's assurance process has established the required identity and proof-of-possession. The application must then use a stable internal subject/account ID for ownership checks; never use the raw CNIC as a bearer credential or expose it in URLs/logs.

Until the authorised NADRA contract and proofing flow are available, keep applicant onboarding in synthetic/test mode and do not accept real identity documents or personal data. The current synthetic service and X-Road test topology are development scaffolding, not a production government integration.
