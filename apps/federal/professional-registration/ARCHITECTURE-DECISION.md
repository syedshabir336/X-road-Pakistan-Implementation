# Architecture decision: federal hosting, independent statutory registers

- Status: Proposed for council and federal authority review
- Date: 2026-12-27
- Scope: PM&DC National Medical & Dental Register and PEC National Engineer Register

## Decision

Use a federally operated hosting and platform-services layer, subject to formal government and council agreements, while preserving PM&DC and PEC as separate statutory data controllers and sole decision-making authorities for their respective registers.

Federal operation of infrastructure does not confer authority to approve, refuse, suspend, renew, correct or publish a professional registration.

## Trust and ownership boundaries

| Concern | Federal platform operator | PM&DC | PEC |
|---|---|---|---|
| Hosting, network, backups, platform monitoring | Operates under approved service agreement | Oversight and service requirements | Oversight and service requirements |
| Practitioner/engineer master records | No independent ownership or discretionary edits | Sole authority for its register | Sole authority for its register |
| Qualification recognition | No decision | Sole authority | Sole authority |
| Registration, renewal, suspension and discipline | No decision | Sole authority for medical/dental practitioners | Sole authority for engineers |
| Council users and role assignment | Provides identity platform if approved | Appoints, authorises and revokes PM&DC users | Appoints, authorises and revokes PEC users |
| Public disclosure and corrections | Implements approved policy | Approves PM&DC disclosure and correction policy | Approves PEC disclosure and correction policy |
| Migration and cutover | Provides technical execution and evidence | Signs off PM&DC source, reconciliation and cutover | Signs off PEC source, reconciliation and cutover |

The councils must obtain legal review and execute the necessary data-controller, processor, hosting, incident-response and service-level agreements before any personal data is loaded.

## Isolation requirements

1. Keep separate application deployments, databases, encryption keys, backup policies, service identities, audit namespaces and secrets for PM&DC and PEC.
2. Do not create a shared professional master-person table or cross-council administrator role.
3. A federal platform operator receives only the minimum time-bound infrastructure access needed for support. Such access is logged, approved, reviewed and cannot perform council registration decisions.
4. Council administrators are scoped to their own council tenant. PM&DC identities cannot access PEC records and vice versa.
5. Public verification APIs expose only fields each council has explicitly approved for public disclosure.
6. Analytics and service-health reporting use aggregate or de-identified metrics unless a separately approved legal basis permits otherwise.

## Identity and authorisation target

The current `STAFF_TOKEN` is a local-development convenience, not production authentication. It must not be deployed for council operations.

Production design must use a council-approved identity provider with:
- individual named accounts; no shared staff credentials;
- phishing-resistant MFA where supported;
- short-lived signed sessions/tokens and secure key rotation;
- role-based access scoped by council, environment and permitted action;
- separation of duties for application review, final approval, suspension and migration;
- periodic access recertification and immediate revocation on staff departure;
- immutable, tamper-evident audit events recording actor, council, action, target, timestamp, reason and correlation ID;
- break-glass access with dual authorisation, alerting and post-event review.

Suggested council roles (to be formally approved by each council):
- Applicant: submit and view only their own application.
- Case officer: view assigned cases and request missing evidence; cannot issue registration.
- Registrar/reviewer: perform qualification and evidence review; cannot administer users.
- Authorised decision-maker: record decisions within delegated statutory authority.
- Register auditor: read-only access to records and audit history.
- Council identity administrator: manage that council's users and roles; cannot decide applications.
- Federal platform operator: infrastructure-only access; no routine access to application content or decision endpoints.

The exact approval quorum and delegation rules must come from each council's own law, regulations and written policies.

## Production data and security controls

Before real records or documents are accepted:
- replace SQLite with a council-dedicated managed relational database and tested point-in-time recovery;
- encrypt data in transit and at rest with separately controlled council keys;
- use private object storage for evidence, malware scanning, file-type validation and strict download authorisation;
- define data minimisation, retention, correction, access-request and secure deletion procedures with legal counsel;
- rate-limit and monitor public verification; prevent bulk enumeration and expose no CNIC, private email, phone or document references;
- apply secure headers, CSRF protections where cookie sessions are used, input validation, dependency scanning, secret scanning, SAST/DAST and independent penetration testing;
- centralise security alerts without centralising council business data;
- test backup restoration, disaster recovery, incident response and breach notification;
- maintain a documented data dictionary, API versioning, change control and accessibility review.

## Migration and cutover gates

Each council proceeds independently:
1. Formal council resolution naming the accountable register owner and authorised project representatives.
2. Signed data-sharing/hosting and controller-processor agreements, approved retention and public disclosure policy.
3. Council-provided authoritative source export, schema mapping and signed source manifest.
4. Reconciliation of duplicates, name changes, categories, expiry, suspension, cancellation, disciplinary restrictions and pending corrections.
5. Dry-run migration and exception report reviewed by council data owners.
6. Staging import with source hashes, row counts, reconciliation totals and audit evidence.
7. Council sample verification and written acceptance of the migrated register.
8. Security, privacy, operational resilience and independent penetration-test sign-off.
9. Written council cutover authorisation, rollback plan and named incident contacts.
10. Public launch only after the council confirms the new register is its authorised system of record.

No migration script or technical administrator can substitute for council sign-off. No development-generated registration identifier is a legal licence.

## Open decisions requiring government and council approval

- Which federal entity is the contracted hosting operator and what statutory mandate supports its role?
- Which government-approved data-centre/cloud location and disaster-recovery region will be used?
- Which identity federation and MFA standard will each council approve?
- What are the lawful public-register fields and permitted search/rate limits?
- What are the records-retention, correction, appeal and breach-notification requirements?
- What are the council-specific delegation matrices, decision quorum and electronic-signature rules?
- What are the service-level objectives, support boundaries, audit access and exit/data-portability obligations?

## Current implementation status

The applications in this repository are development demonstrators. They use SQLite and a shared-secret staff gate for local testing. This ADR is a target governance and architecture proposal, not evidence that a federal hosting agreement, council identity federation, production controls or legal authorisation already exist.
