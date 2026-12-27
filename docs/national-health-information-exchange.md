# Pakistan National Health Information Exchange (N-HIE)

## Status and scope

This document defines the first implementation boundary for a proposed nationwide health-record and e-prescription exchange. It is an architecture and engineering specification, not evidence of government approval, hospital participation, legal authority, clinical certification, or production readiness.

The repository may contain synthetic fixtures and test-only services. Never put real patient records, CNICs, prescriptions, credentials, certificates, or production endpoints in source control.

## Current repository implementation snapshot

A local synthetic-only FastAPI sandbox now exists at `apps/federal/health-information-exchange/` and is exposed by root Compose on loopback port 8800. It demonstrates provider record submission, patient retrieval, organization/resource-scoped consent grant and revocation, clinician retrieval, patient access history, and a demo prescription verification/one-time dispense workflow.

The sandbox stores provider-side FHIR-shaped payloads in a separate provider adapter database and stores locators, consent state, prescription status, and audit metadata in the exchange database. This is a logical separation inside one local deployment, not a live multi-hospital federation.

The API rejects non-demo patient keys and checks that each submitted FHIR resource's subject matches the patient key in the request. Automated tests cover patient isolation, consent denial/revocation, provider authentication, subject mismatch, and one-time dispensing. GitHub Actions has passed the initial health-exchange test run; later changes are subject to their own workflow runs.

Known prototype gaps: no national patient identity proofing, no real OAuth/OIDC or professional credential issuer, no production policy engine, no signed prescriptions, no FHIR package/profile validation, no external provider adapters, no live X-Road service registration, and no real patient data. The local demo must not be used for clinical care.

## Product outcome

A citizen can obtain a longitudinal view of health information contributed by participating hospitals, clinics, laboratories, and pharmacies, and can present a verifiable electronic prescription at an authorized pharmacy anywhere in the country.

"Entire record" means the records made available by connected providers, with clear provenance and coverage dates. It must never imply that an unconnected hospital's records have been discovered or imported.

## Architecture decision: federated records, national discovery

Do not build a single central clinical-record database.

- **Provider systems remain systems of record.** Each hospital retains custody of its source clinical documents and maintains its own clinical database.
- **National patient identity index** maps a verified national patient identifier to a random exchange patient key. It stores the minimum identity attributes needed for matching and duplicate-resolution workflows; it is not a clinical chart.
- **Provider directory** lists participating organizations, facilities, endpoints, service capabilities, status, and organization credentials.
- **Consent and authorization service** records patient grants, representative authority, clinician purpose-of-use, scope, expiry, revocation, and emergency access events.
- **Federated record locator** stores pointers/metadata (provider, record type, dates, resource identifier, provenance), not the clinical payload.
- **Provider adapters** expose standards-based APIs and retrieve records from the originating provider on an authorized request.
- **E-prescription service** issues signed, uniquely identified prescriptions and maintains status events. The originating prescriber remains responsible for the clinical order.
- **Audit service** records access decisions and security events without copying sensitive clinical payloads into logs.

The national exchange must not become a general-purpose search interface for browsing a person's health history.

## Logical topology

```text
Citizen / authorized representative
       | identity proofing + consent + access receipt
       v
National patient identity & consent services
       | exchange patient key / policy decision
       v
National health exchange gateway
       | provider discovery + authorized request
       +-------------------+-------------------+
       v                   v                   v
  Hospital A          Hospital B           Lab / Pharmacy
  FHIR R4 API         FHIR R4 API           FHIR R4 API
  local EHR           local EHR             local system
       |                   |                   |
       +---- X-Road security servers / approved trust domain ----+
```

X-Road provides secure organization-to-organization transport, authentication, integrity, and auditability. It does not itself provide patient identity matching, clinical semantics, consent policy, or FHIR interoperability; those are separate application services.

## Standards and resource profile

Use HL7 FHIR R4 as the initial exchange baseline, with a Pakistan national implementation guide/profile set governed by the health authority. Pin exact FHIR version and terminology releases in implementation artifacts; do not silently mix R4 and R5 payloads.

Initial resource mapping:

| Capability | FHIR resource(s) | Required provenance |
|---|---|---|
| Patient identity reference | Patient, Identifier | Issuing authority, verification status, match confidence |
| Hospital/clinic directory | Organization, Location, HealthcareService, Endpoint | Registry issuer, status, service scope |
| Clinician identity | Practitioner, PractitionerRole | Licensing/credential authority and validity |
| Visits | Encounter | Facility, responsible practitioner, encounter period |
| Diagnoses/problems | Condition | Clinical status, verification status, recorder, source |
| Allergies | AllergyIntolerance | Clinical/verification status, reaction, source |
| Medication history | MedicationStatement, MedicationRequest, MedicationDispense | Prescriber, pharmacy, status, timestamps |
| E-prescription | MedicationRequest | Unique prescription identifier, signer, validity, status |
| Lab orders/results | ServiceRequest, Observation, DiagnosticReport, Specimen | Performing lab, method where applicable, units, reference range |
| Reports/documents | DiagnosticReport, DocumentReference, Binary (restricted) | Author, custodian, content hash, media type |
| Consent | Consent | Subject, actor, purpose, scope, period, policy version |
| Audit | AuditEvent, Provenance | Requesting actor, source, decision, action, timestamp |

National profiles must define identifier systems, required elements, terminology bindings, units, language support, and validation rules. Use recognized terminology systems where licensed and available (for example SNOMED CT, LOINC, UCUM, and ICD-10); maintain explicit mappings and never treat code-system labels as interchangeable.

## Patient identity and matching

- Use a verified national identifier only through an approved identity-provider integration and legal basis. Do not expose CNIC as a URL path, public API key, log field, or exchange-wide clinical identifier.
- Issue a random, non-meaningful exchange patient key. Provider-local patient IDs remain local.
- Support assisted identity proofing and a documented duplicate/merge review process. Never auto-merge records on name or date of birth alone.
- Record match method, confidence, source, verifier, and timestamp.
- Define safe workflows for newborns, minors, guardians, deceased persons, refugees, people without a CNIC, and identity disputes before production.
- A patient match is not authorization to view the patient's records.

## Consent, authorization, and emergency access

Every clinical read or write must pass a policy decision before data is returned or committed.

Minimum decision inputs:
- Authenticated human actor and organization/service identity.
- Verified patient/exchange identifier and patient-match confidence.
- Active treatment relationship or other explicitly authorized purpose.
- Patient consent or a documented lawful basis approved by the governing authority.
- Resource category and requested operation.
- Scope, time window, consent expiry/revocation, and any sensitive-data restrictions.
- Request context and applicable policy version.

Default-deny rules:
- No anonymous clinical access.
- No broad staff, employer, insurer, law-enforcement, or administrative browsing.
- No access solely because a user knows a CNIC or patient identifier.
- No silent secondary use for research, analytics, marketing, or model training.
- Consent revocation blocks future access; it does not erase legally retained source records or retroactively invalidate a completed clinical action.

Emergency "break-glass" access must require a declared emergency reason, narrow scope, short expiry, prominent warning, immutable audit event, and retrospective independent review. It must not be a generic bypass.

Patients need a portal or assisted channel to view access history, grant/revoke access, nominate representatives, and report suspected misuse. Provide accessible Urdu and provincial-language journeys, with non-digital alternatives.

## E-prescription lifecycle

1. A verified, appropriately licensed prescriber authenticates with an organization-bound professional identity.
2. The prescriber creates a FHIR MedicationRequest with patient, medication concept, dose, route, frequency, duration, quantity, refills, substitution rules, clinical instructions, and validity period as applicable.
3. The prescription receives a globally unique identifier and is digitally signed by an approved signing service/key.
4. The patient receives a QR code or reference token containing only an opaque identifier and integrity protection; it must not expose diagnosis or medication details in the QR payload.
5. A participating pharmacy authenticates, resolves the prescription, verifies signature, patient match, validity, status, and dispensing authorization.
6. The pharmacy records a MedicationDispense event, quantity dispensed, partial-fill status, dispenser, pharmacy, and timestamp.
7. Cancellation, expiry, replacement, and reversal are explicit events; never silently overwrite the original order.
8. Duplicate dispensing is prevented with atomic status transitions and idempotency keys. Partial fills and controlled medicines require policy-specific rules and enhanced audit.

The exchange must not recommend a drug, calculate a treatment plan, or replace prescriber judgment. Clinical decision support, interaction checking, formulary rules, and controlled-drug policy require separate clinical governance and validation.

## Security and privacy controls

- Mutual TLS between registered organization endpoints, with certificate lifecycle, revocation, and service identity governance.
- OAuth 2.0 / OpenID Connect for human and application authentication; short-lived scoped tokens and audience validation.
- Attribute- and purpose-based authorization; policy enforcement at every provider boundary, not only at the national gateway.
- Encryption in transit and at rest, managed keys, rotation, separation of duties, and tested backup/restore.
- Append-only, tamper-evident audit with synchronized clocks; logs must exclude clinical payloads, access tokens, CNICs, and unnecessary identifiers.
- Rate limits, abuse detection, endpoint allowlists, schema validation, replay protection, idempotency, and anti-enumeration controls.
- Data minimization, retention schedules, correction workflows, breach response, independent security testing, and vendor access controls.
- Threat model insider misuse, stolen clinician accounts, patient misidentification, malicious provider endpoints, ransomware, compromised signing keys, and national-index compromise.
- Establish independent security, privacy, clinical safety, and accessibility review before any real-data pilot.

## X-Road service boundary (proposed)

Register separate services with explicit service owners and access-control lists, for example:

- `health.patient.resolve.v1` — identity resolution; returns an opaque exchange key and match status only.
- `health.provider.directory.v1` — participating provider discovery.
- `health.record.metadata.v1` — authorized metadata/pointer lookup.
- `health.record.read.v1` — authorized provider-originated FHIR resource retrieval.
- `health.consent.evaluate.v1` — policy decision and consent status.
- `health.prescription.create.v1` — submit signed prescription.
- `health.prescription.verify.v1` — verify prescription and current status.
- `health.prescription.dispense.v1` — record a pharmacy dispense event.
- `health.audit.receipt.v1` — patient-facing access receipt retrieval.

These are proposed service identifiers, not registered live X-Road services. Define request/response schemas, error codes, rate limits, data classification, consumer ACLs, and operational owners before publication. Do not expose an unrestricted "get all records by CNIC" endpoint.

## Rollout plan and acceptance gates

### Phase 0 — governance and safety
- Name the accountable national health authority and provincial data custodians.
- Complete legal basis, data-protection impact assessment, clinical safety case, data-sharing agreements, retention policy, patient-rights policy, and incident responsibilities.
- Approve national FHIR profiles, terminology governance, patient identity rules, clinician credential sources, and pharmacy rules.

### Phase 1 — synthetic interoperability sandbox
- Implement synthetic patient, organization, practitioner, encounter, observation, allergy, medication, consent, audit, and prescription fixtures.
- Build a FHIR R4 validation pipeline and provider adapter contract tests.
- Demonstrate consent-denied, consent-revoked, wrong-patient, wrong-organization, expired-prescription, duplicate-dispense, partial-fill, and break-glass review scenarios.
- Use no real CNICs or patient data.

### Phase 2 — controlled provider pilot
- Select a small set of willing, formally authorized providers and pharmacies.
- Complete identity proofing, security-server onboarding, endpoint verification, clinical workflow validation, staff training, and support arrangements.
- Run parallel reconciliation and independent penetration/security testing before enabling clinical use.

### Phase 3 — provincial expansion
- Expand provider by provider with measurable data quality, uptime, latency, safety, and equity gates.
- Provide offline/low-connectivity workflows that queue safely and reconcile without duplicate orders or dispensing.

### Phase 4 — national scale
- Expand only after governance, funding, operational support, disaster recovery, independent oversight, and interoperability conformance are proven across provinces and provider types.

## Synthetic acceptance tests

1. A patient can view only records returned by connected providers.
2. An unconnected facility is shown as unavailable/not connected, never as having no records.
3. A patient identifier alone cannot retrieve clinical data.
4. An unauthorized clinician receives a deny decision.
5. A valid, scoped consent allows only the approved resource categories and period.
6. Revoked/expired consent blocks subsequent requests.
7. Wrong-patient and low-confidence identity matches fail closed.
8. Provider provenance is preserved on every retrieved resource.
9. A clinician without a valid credential cannot issue a prescription.
10. A pharmacy can verify a valid signed prescription without seeing unrelated patient history.
11. Expired, cancelled, or already fully dispensed prescriptions cannot be dispensed again.
12. Partial dispensing records the remaining authorized quantity atomically.
13. Duplicate requests with the same idempotency key do not create duplicate prescriptions or dispense events.
14. Break-glass access generates a high-priority audit event and review task.
15. Audit records do not contain clinical payloads, tokens, or raw national identifiers.
16. Patient access history shows who accessed what category, from which organization, when, and under which purpose.
17. A provider outage does not cause the exchange to invent or cache stale clinical facts as current.
18. All fixtures and test outputs are synthetic and contain no real personal data.

## External standards references

- HL7 FHIR R4: https://hl7.org/fhir/R4/
- HL7 FHIR security and privacy: https://hl7.org/fhir/R4/secpriv-module.html
- HL7 FHIR Consent: https://hl7.org/fhir/R4/consent.html
- HL7 FHIR MedicationRequest: https://hl7.org/fhir/R4/medicationrequest.html
- HL7 FHIR AuditEvent: https://hl7.org/fhir/R4/auditevent.html
- X-Road documentation: https://docs.x-road.global/

## Explicit non-goals for this repository milestone

- No live national health identity or NADRA integration.
- No production patient database or real patient record ingestion.
- No assertion that all hospitals or pharmacies are connected.
- No live prescribing, dispensing, or clinical decision support.
- No production trust-domain registration, clinician licensing verification, signing-key issuance, or national policy approval.
- No central copy of every citizen's clinical record.
