# National health information exchange

**Status: architecture specification only.** This directory reserves the federal application boundary for a future standalone health-exchange service. It is not yet a runnable API and must not be used with real patient information.

The current approved design is documented in [the national health information exchange specification](../../../../docs/national-health-information-exchange.md).

## Intended service responsibilities

- National provider and endpoint directory.
- Patient-linking service that issues opaque exchange identifiers; no raw CNIC in clinical resource URLs.
- Consent and purpose-of-use policy decision point.
- Federated record locator containing metadata/pointers only.
- FHIR R4 gateway and provider adapters; clinical payloads remain with source providers.
- E-prescription identifier, signature-verification, status, and dispense-event coordination.
- Patient access receipts and security audit events.

## Data ownership

The federal service must not become a central repository of all diagnoses, notes, images, laboratory results, or prescriptions. Provider organizations remain custodians of source records and must enforce authorization locally as well as at the exchange gateway. A national locator may contain only the minimum metadata needed to route an authorized request.

## Implementation gates

Before adding a runnable service:
1. Approve national governance, lawful basis, privacy impact assessment, data-sharing agreements, and patient-rights processes.
2. Pin FHIR R4 profiles, terminology bindings, identifier systems, and validation packages.
3. Specify authentication, clinician credential verification, consent policy, emergency access review, audit retention, and key management.
4. Add isolated database configuration, migrations, Dockerfile, dependency lock/pins, tests, and independent CI.
5. Use synthetic-only fixtures and demonstrate default-deny behavior before any real-data pilot.

No live NADRA, hospital, laboratory, pharmacy, provincial health-system, or national X-Road trust-domain integration is present.
