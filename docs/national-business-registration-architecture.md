# ADR: National Business Registration Platform

- **Status:** Accepted as the project target architecture; subject to statutory, institutional, security, and procurement approvals before production.
- **Date:** 2026-12-28
- **Scope:** National business-registration portal, workflow platform, registry index, migration, and X-Road interoperability.

## Decision

Build and operate a new, project-owned nationwide Business Registration Portal and its underlying business-registration platform. The platform replaces fragmented filing portals as the intended applicant-facing channel through a governed, phased migration. It is not an aggregator whose primary function is to forward applicants into legacy portals.

The platform owns the unified applicant experience, application workflow, case tracking, document intake, payment orchestration, notifications, national discovery and verification index, migration tooling, and its canonical data model. It exposes governed services through the Pakistan X-Road interoperability layer.

## Legal authority and register custody

A single national portal does not by itself transfer statutory powers, legal custody, or decision-making authority. Until legislation, delegation, or formal inter-governmental instruments provide otherwise:

- SECP remains the competent authority for company registrations within its statutory remit.
- The relevant provincial Registrar of Firms remains the competent authority for partnership-firm registrations under the applicable provincial law.
- The national platform may receive applications, validate completeness against approved rules, route cases, manage workflow, collect authorised fees, display status, and publish only lawfully disclosable verification data.
- A statutory registration, rejection, amendment, suspension, or dissolution decision must be attributable to the legally competent authority and an authorised officer.
- The national index is a discovery and verification projection, not a substitute for the legally authoritative register unless law and formal agreements expressly establish it as such.

Authority-specific workspaces, permissions, decision records, and audit trails must remain segregated. A national operator role must not silently confer statutory registrar powers.

## Target service topology

```text
Applicants / businesses / authorised agents
                  |
       National Business Portal
                  |
 National application & workflow platform
     |            |             |
 Identity     Payments      Documents /
 & access     orchestration evidence
                  |
       National business index
                  |
     X-Road interoperability layer
        /          |           \
      SECP     Provincial     Other authorised
               registrars     government services
```

X-Road is the secure, auditable system-to-system interoperability layer. It is not the citizen portal, workflow engine, identity-proofing service, statutory authority, or legal basis for data exchange. Every X-Road service requires an approved purpose, legal basis, member identity, access policy, data classification, retention rule, and versioned contract.

## National platform capabilities

1. **One applicant journey:** one portal, account, application experience, status tracker, document submission journey, and accessible service catalogue.
2. **Jurisdiction engine:** resolve the competent registrar from entity type, statutory jurisdiction, and approved business-location rules. Do not infer jurisdiction from an applicant's residence or an unverified address.
3. **Workflow orchestration:** receive and validate applications, maintain queues and service-level clocks, route cases, record requests for correction, and capture authority decisions.
4. **National business identity and index:** maintain a stable platform identifier and a national search/verification projection with source authority, source-register reference, provenance, effective dates, and reconciliation status. Do not represent a project-generated identifier as a legally assigned registration number.
5. **Authority workspaces:** provide registrar and supervisor queues, role- and jurisdiction-scoped decisions, audit history, and controlled correction processes.
6. **Migration and reconciliation:** import approved legacy data with source references, provenance, batch manifests, duplicate detection, conflict queues, and signed acceptance. Preserve original source identifiers and do not silently overwrite conflicts.
7. **Interoperability:** publish versioned X-Road service contracts for authorised verification, status, and exchange operations. Do not imply that a live member, Security Server, trust domain, or government connection exists until formally onboarded and tested.

## Legacy portal replacement and cutover

Existing federal and provincial portals are transition sources and dependencies, not the target user experience. Each jurisdiction follows a controlled migration:

1. Inventory legal registers, filing channels, data fields, case states, documents, fee rules, integrations, and responsible officers.
2. Obtain written authority to access, process, migrate, retain, and reconcile each dataset.
3. Map source records to the national canonical model; retain source keys and provenance.
4. Run a trial migration and reconcile counts, identifiers, status, ownership, and document references with the source authority.
5. Obtain registrar sign-off on exceptions and authoritative cutover snapshots.
6. Launch the new portal for the agreed scope, with a documented rollback and continuity plan.
7. Retire legacy filing channels only after legal approval, operational acceptance, applicant communications, records-retention arrangements, and successful cutover.
8. Preserve legally required historical records and audit evidence. Do not scrape, bypass access controls, or migrate data without authority.

No production migration or live government connection is authorised by this repository change.

## Jurisdiction rules and Balochistan pilot

Jurisdiction rules must be versioned data, not scattered conditionals. Each rule records its jurisdiction, entity type, competent authority, legal source, provision, effective date, review status, and any statutory service target.

For the Balochistan partnership-firm pilot:

- The Partnership Act, 1932 (as applicable in Balochistan), governs the registration statement and Registrar's entry.
- The Balochistan Partnership (Amendment) Act, 2022 amended section 59 to include the words "within 48 hours".
- The official Directorate General of Industries & Commerce identifies the Director of Industries as Registrar of Firms.
- The application model must capture the section 58 particulars: firm name; principal place of business and other places; date each partner joined; full names and addresses of partners; duration; and required signatures/authorisation and verification.
- The 48-hour rule must be shown as a statutory target requiring legal confirmation of the precise start event, treatment of incomplete statements, calendar/business-hour computation, holidays, pauses, and evidence of receipt. Do not start the clock on an unsubmitted draft or assume a business-hours interpretation in code.
- The platform may orchestrate the case, but the authorised Registrar remains responsible for the statutory entry and decision.

Official references (verify current consolidated law and rules with the competent authority before production):
- Partnership Act, 1932: https://industries.balochistan.gov.pk/wp-content/uploads/2025/01/THE-PARTNERSHIP-ACT-1932.doc-1.pdf
- Partnership Balochistan (Amendment) Act, 2022: https://industries.balochistan.gov.pk/wp-content/uploads/2025/01/THE-PARTNERSHIP-BALOCHISTANAMENDMENT-ACT-2022.pdf
- Directorate registration information: https://dgicb.gob.pk/registration/

## National business identifier

The platform may assign an internal, immutable platform ID to every application and indexed business record. The internal ID must be namespaced and must never be confused with a statutory registration number. Statutory identifiers remain issued by the legally competent authority. The national index stores both identifiers, their issuing authority, source system, validity, and provenance.

## Security, privacy, and operational controls

- Separate applicant, platform-operator, registrar, supervisor, auditor, and migration-administrator roles.
- Enforce authority and province scope server-side on every read and write.
- Record actor, authority, purpose, correlation ID, action, outcome, timestamp, and source provenance in tamper-evident audit records.
- Minimise personal data in public search and verification responses.
- Define lawful basis, notices, retention, correction, access, disclosure, breach response, and data-sharing agreements before production.
- Use idempotency, replay protection, bounded retries, and explicit error semantics for cross-agency calls.
- Keep secrets, signing keys, and X-Road trust material in approved key-management infrastructure.
- Development and tests use synthetic data only.

## Delivery sequence

1. National architecture and statutory-authority boundary (this decision).
2. Balochistan partnership application and registrar workflow, with source-linked rules and tests.
3. National jurisdiction and entity-type policy catalogue.
4. National index, provenance, verification, and identifier model.
5. Legacy migration, reconciliation, and cutover tooling.
6. X-Road service contracts and controlled member onboarding.
7. Applicant portal and authority workspaces.
8. Jurisdiction-by-jurisdiction rollout, acceptance, and legacy-channel retirement.

## Non-goals and readiness gates

This decision does not claim government sponsorship, statutory authority, production readiness, or an operational X-Road trust domain. It does not authorise access to existing government systems or data. Production requires legal opinions, formal authority agreements, approved data-sharing instruments, privacy and threat assessments, independent security testing, registrar acceptance, operational support, disaster recovery, and formal X-Road member onboarding.
