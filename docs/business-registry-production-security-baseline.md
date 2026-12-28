# Business Registry Production Security Baseline

- **Status:** Required design and acceptance baseline; implementation and authority approval outstanding.
- **Applies to:** National applicant portal, registrar workspaces, business-registry APIs, evidence services, registry databases, and X-Road-facing integrations.
- **Data classification:** Treat application records, partner particulars, identity evidence, deeds, signatures, and registrar notes as restricted personal or official information until the competent data controller assigns a formal classification.

## 1. Current implementation boundary

The repository currently provides synthetic workflow records, OIDC validation hooks, authority/province checks, applicant ownership checks, static pilot portals, evidence metadata fields, and workflow-event history. It does **not** provide production identity proofing, a production browser sign-in/session lifecycle, binary evidence upload, object storage, malware scanning, quarantine, document preview, retention enforcement, immutable off-system audit retention, or a production security operations function.

Do not enable public filings or submit real personal data until the controls and launch gates in this document are implemented, independently tested, and approved by the competent authorities and data controllers.

## 2. Identity and session controls

### Applicant identity
- Use the authority-approved identity provider and OIDC Authorization Code flow with PKCE; do not ask users to paste bearer tokens into a public page.
- Validate issuer, audience, signature, allowed algorithm, expiry, issued-at, nonce/state at the client callback, and session status/revocation as appropriate to the provider profile.
- Require MFA or an approved risk-based step-up for sensitive actions, including submission, changes to ownership/authorised agents, and access to restricted records.
- Bind the application owner to a stable, non-reassignable identity subject from the verified issuer. Namespace the subject by issuer; never accept ownership identity from request JSON.
- Define recovery, account linking, delegated-agent authority, lost-device, session expiry, and revocation procedures.

### Registrar and operator identity
- Provision registrar identities only after documented appointment/authority verification by the relevant institution.
- Use least-privilege roles and explicit authority, jurisdiction, and province claims. Deny by default if claims are absent, stale, contradictory, or outside the officer's appointment.
- Separate Registrar, Supervisor, Auditor, Credential Administrator, platform operator, and migration operator privileges. Auditors must be read-only.
- Require MFA and managed devices for privileged roles. Review access periodically and revoke it immediately when an appointment ends.
- Never use shared production registrar credentials or a national operator credential as a substitute for a statutory officer identity.

### Session and browser protections
- Use secure, HttpOnly, SameSite cookies for server-managed sessions, rotate session identifiers after authentication and privilege changes, and implement CSRF protection for cookie-authenticated mutations.
- Keep access tokens out of localStorage, sessionStorage, URLs, analytics, crash reports, and browser logs.
- Apply a restrictive Content Security Policy, frame protections, Referrer-Policy, Permissions-Policy, and HSTS at the production edge. Externalise scripts/styles or use approved per-response nonces/hashes; do not weaken CSP to accommodate unsafe inline code.
- Set no-store on authenticated and sensitive responses. Avoid caching case data at reverse proxies, CDNs, and service workers.

## 3. Evidence intake and document security

The current API accepts metadata references only. A future upload capability must be a separate, explicitly approved service and must not treat a client-supplied filename, media type, digest, or storage reference as proof that a document is safe or authentic.

### Required upload pipeline
1. Authenticate and authorise the applicant/agent against the target application before issuing a short-lived upload intent.
2. Enforce per-file and per-application size limits, count limits, upload quotas, rate limits, and request timeouts before accepting content.
3. Allowlist required formats; verify extension, declared MIME type, file signature/magic bytes, and parser compatibility. Reject archives, executable content, encrypted files, malformed PDFs, and unsupported formats unless a separately approved process exists.
4. Stream uploads to an isolated quarantine bucket using random server-generated object keys. Keep the bucket private and inaccessible to browsers and public networks.
5. Compute SHA-256 on the server while streaming. Record the server digest, size, detected type, upload actor, application, time, and object version. Never trust a client digest.
6. Scan with maintained malware engines and, where required, content disarm/reconstruction. Record engine/version, scan time, signature database version, and result. Fail closed if scanning is unavailable or times out.
7. Keep objects quarantined until all required scans and policy checks succeed. A failed, inconclusive, or skipped scan must not become downloadable by applicants or officers.
8. Promote clean objects to a private, versioned evidence store. Use short-lived, application-bound signed download URLs or an authenticated streaming proxy. Do not expose bucket paths or permanent public URLs.
9. Generate previews in a sandbox with network access disabled. Serve downloads with safe content-disposition, nosniff, and restrictive CSP; never render active content in the application origin.
10. Record every upload, replacement, scan, quarantine, release, access, export, and deletion as an audit event. Replacing evidence must create a new immutable version; never silently overwrite the prior object.

### Storage and encryption
- Use an institution-approved object-storage service with encryption in transit and at rest, managed key rotation, versioning, private network access, and independent backup.
- Separate quarantine, clean evidence, backup, and disaster-recovery storage roles and credentials.
- Bind object access to application ID, jurisdiction, applicant/agent relationship, and officer authority at the service boundary. A guessed object key must never grant access.
- Do not store binary evidence in the relational database, application container filesystem, source repository, or logs.
- Define data residency and cross-border transfer restrictions before selecting a storage region/provider.

### Evidence lifecycle
- Define an evidence schedule by legal record class and jurisdiction, including retention start event, minimum/maximum period, legal holds, appeal/litigation holds, and authorised disposal.
- Suspend deletion when a valid legal hold applies. Record the legal basis, authority, scope, approver, start, review date, and release.
- Deletion must cover primary objects, replicas, derived previews, temporary files, and expired backups according to a documented schedule; retain a minimal deletion certificate/audit record where lawful.
- Applicants must see only their own permitted evidence; a Registrar sees only cases within the officer's assigned statutory scope; auditors receive read-only access under an approved purpose.

## 4. API, application, and data controls

- Enforce object-level authorisation on every read, mutation, download, export, and audit query. Test horizontal privilege escalation across applicants, provinces, authorities, and roles.
- Validate all input server-side with bounded lengths, strict schemas, safe parsers, and explicit state-transition rules. Reject unknown fields on high-risk commands where compatible with versioning.
- Apply rate limits, abuse detection, idempotency keys for retryable mutations, request size limits, bounded concurrency, and consistent error responses.
- Use parameterised database access, least-privilege database roles, encrypted connections, managed secrets, and separate credentials per environment/service.
- Encrypt restricted data at rest and in transit. Restrict access to production databases and backups; log privileged access and exports.
- Minimise public registry projections. Publish only fields that have an approved legal basis and disclosure policy; never expose identity evidence, private addresses, signatures, or internal notes in public search by default.
- Do not allow a national platform ID to masquerade as a statutory registration number. Preserve issuing authority and source-register provenance.
- Treat all evidence metadata as untrusted until verified against the server-side object record.

## 5. Audit integrity and statutory decision controls

- Capture actor subject, issuer, authority, role, jurisdiction, application, action, outcome, timestamp, correlation ID, and relevant before/after state for every privileged action.
- Keep business workflow events append-only at the application layer and export security-relevant audit events to a separately administered, tamper-evident log service. Database administrators must not be able to erase both the business record and the independent audit trail.
- Synchronise systems to an approved time source and record timestamps in UTC with a consistent precision.
- Restrict audit searches and exports by authority, case, and approved purpose. Log access to audit data.
- Require a reasoned note for correction, rejection, override, and exceptional workflow actions. Require the statutory officer's verified identity for legal decisions.
- Never auto-register, auto-reject, infer legal sufficiency, or issue an official registration number unless a competent authority has formally approved a lawful delegated process. This project currently records a Registrar-supplied decision only.
- Keep statutory clocks disabled until legal counsel and the competent authority approve the trigger, completeness rules, time basis, holidays, pauses, exception handling, and evidence of receipt.

## 6. X-Road and inter-agency exchange

- Require formal member onboarding, approved Security Server configuration, trust material, service-owner approval, data-sharing agreement, purpose limitation, and versioned service contracts.
- Authenticate the calling member and authorise each service and data element. Use least privilege, request correlation, replay/idempotency controls, bounded retries, and explicit error semantics.
- Log the member identity, service, purpose, request correlation, response outcome, and data classification without duplicating unnecessary personal data into logs.
- Do not treat a successful transport-level exchange as legal authority to disclose data or as a statutory decision.
- Keep synthetic test members and trust material isolated from production.

## 7. Operations and incident readiness

- Maintain separate development, test, staging, and production environments with no production data in lower environments.
- Store secrets and signing keys in approved KMS/HSM or secret-management infrastructure; rotate and revoke them through tested procedures.
- Establish vulnerability management, dependency/container scanning, patch SLAs, secure build provenance, code review, and independent penetration testing.
- Monitor authentication failures, privilege denials, unusual downloads/exports, upload scan failures, queue anomalies, database access, and X-Road exchange errors.
- Define incident severity, 24/7 escalation where required, evidence preservation, regulator/controller notification duties, applicant communications, and recovery objectives.
- Test encrypted backups, point-in-time recovery, restore drills, regional recovery, and business continuity with the competent authorities.
- Establish support ownership, service levels, capacity planning, maintenance windows, accessibility testing, and disaster-recovery exercises.

## 8. Release gates

A production release is blocked until each gate has an accountable owner and retained evidence of acceptance.

| Gate | Minimum acceptance evidence |
|---|---|
| Legal and governance | Current legal opinion; competent-authority designation; data controller/processor roles; approved notices, sharing instruments, retention schedule, and statutory workflow rules |
| Identity | Approved OIDC profile; production client registration; MFA; appointment-backed registrar provisioning; tested revocation and recovery |
| Authorisation | Automated cross-applicant, cross-province, cross-authority, role, object, and evidence-access tests; independent review of privilege boundaries |
| Evidence | Upload pipeline, server-side hashing, quarantine, malware scanning, fail-closed behavior, private versioned storage, safe preview/download, retention and legal holds |
| Audit | Independent tamper-evident audit sink, privileged access monitoring, time synchronisation, retention, and tested export/review |
| Platform security | Threat model, privacy impact assessment, secure configuration, dependency/container scans, penetration test, remediation sign-off |
| Operations | Monitoring, incident response, support rota, backups/restores, disaster recovery, capacity and continuity plans |
| Accessibility and usability | Independent accessibility review and tested assisted/digital inclusion journeys |
| Authority acceptance | Registrar UAT, written workflow and decision acceptance, staff training, delegation matrix, and signed go-live approval |
| Interoperability | X-Road member onboarding, service contract approval, trust configuration, data-sharing authority, and end-to-end conformance tests |

A checklist item is not complete because a design document exists. The release owner must link each gate to implementation, test evidence, named approver, and approval date.

## 9. Immediate implementation sequence

1. Complete a formal threat model and privacy impact assessment with the data controller and competent registrars.
2. Integrate the approved applicant and officer identity providers using authorization-code flows, MFA, appointment-backed provisioning, and production session management.
3. Implement the evidence service as an isolated subsystem following the upload/quarantine/promote lifecycle above.
4. Add independent audit export and retention controls.
5. Complete object-level authorisation and negative security tests for every endpoint and evidence operation.
6. Complete penetration testing, accessibility review, disaster-recovery exercises, Registrar UAT, and written go-live approval.

Until then, retain synthetic-only mode and metadata-only evidence references.