# Islamabad Police Citizen and Officer Portals — Implementation Specification

**Status:** Initial UI prototype and implementation baseline  
**Repository strategy:** Monorepo  
**Pilot agency:** Islamabad Police  
**Data status:** Synthetic-only until written authorization, privacy/legal review, security assessment and agency acceptance  
**Production decision:** NO-GO

This specification adds the first agency-facing portal pair to the existing repository without changing the current X-Road topology or legacy backend. The repository's department-owned application principle remains in force: agency-specific business rules and records belong to the Islamabad Police application boundary; inter-agency exchange is through separately approved, versioned X-Road contracts.

## 1. Scope

### Citizen portal
- Public service directory and service guidance.
- Citizen account registration and secure sign-in through an approved OIDC identity provider.
- Complaint/service-request submission.
- Server-issued reference number.
- Applicant-owned status tracking.
- Requests for additional information.
- Secure, policy-controlled document upload when approved.
- Notification preferences and delivery history.
- Accessible, responsive English/Urdu interface.

### Officer portal
- Staff sign-in with MFA and managed account lifecycle.
- Work queue scoped to the officer's authorized organizational unit.
- Intake validation and triage.
- Assignment and reassignment under policy.
- Case/complaint status updates.
- Supervisor review and return-for-information.
- Controlled document access.
- Search limited by role, assignment, purpose and organizational scope.
- Operational reporting with aggregate disclosure controls.
- Complete audit history for sensitive actions.

### Explicit exclusions from the first portal release
- Automated FIR registration or legal determination.
- Predictive policing, risk scoring, facial recognition or bulk identity search.
- Unrestricted cross-agency record search.
- Automatic disclosure of investigation details to complainants.
- Real CNIC/biometric verification without a formally approved provider and lawful basis.
- Live deployment, production credentials or government data.

An online complaint is an intake record only. It is not, by itself, an FIR, an investigation finding, or a legal determination. The authorized agency process controls any formal registration or legal action.

## 2. Repository placement

The existing repository is a monorepo with department-owned applications and no shared internal database. The first portal UI prototypes are placed at:

- `apps/agencies/islamabad-police/citizen-portal/`
- `apps/agencies/islamabad-police/officer-portal/`

The initial backend service should be added as an independently deployable application:

- `apps/agencies/islamabad-police/service/`

The backend service must own its migrations, database, tests, Dockerfile, environment contract and operational README. It must not import internal models from another agency's application or extend the legacy `backend/` tree. Shared protocol helpers may move to a separately versioned package only after an explicit compatibility review.

## 3. Citizen portal routes and pages

| Route | Purpose | Authorization |
|---|---|---|
| `/` | Public home and service directory | Public |
| `/sign-in` | OIDC sign-in initiation | Public |
| `/callback` | OIDC authorization response | State/nonce/PKCE validation |
| `/complaints/new` | New complaint intake | Authenticated citizen |
| `/complaints` | Applicant's own submissions | Authenticated citizen |
| `/complaints/{reference}` | Applicant-owned status and permitted updates | Owner-only server check |
| `/profile` | Contact and notification preferences | Authenticated citizen |
| `/help` | Guidance and accessibility | Public |

## 4. Officer portal routes and pages

| Route | Purpose | Authorization |
|---|---|---|
| `/staff/sign-in` | Staff OIDC sign-in | Public entry; MFA policy |
| `/staff/dashboard` | Workload summary | Staff + organizational scope |
| `/staff/queue` | Intake queue | Intake role + assigned unit |
| `/staff/complaints/{id}` | Complaint workspace | Object-level permission |
| `/staff/assignments` | Assignment management | Assignment permission |
| `/staff/supervision` | Supervisor review | Supervisor permission |
| `/staff/reports` | Approved aggregate reports | Reporting permission |
| `/staff/audit` | Restricted audit viewer | Auditor/security role |

The browser must never be the authorization authority. Every request is authorized server-side using identity, role, organizational scope, record relationship, action and purpose.

## 5. Roles and authorization matrix

Roles are scoped to an agency and an organizational unit. A role name alone is insufficient; the server must also check the user's active posting, permitted unit, record assignment and requested action.

| Capability | Citizen | Intake officer | Investigator | Supervisor | Station admin | Auditor |
|---|---:|---:|---:|---:|---:|---:|
| Create own submission | Yes | No | No | No | No | No |
| View own permitted status | Yes | No | No | No | No | No |
| View intake queue | No | Scoped | Assigned | Scoped | Scoped | No |
| Triage submission | No | Yes | No | Yes | Policy | No |
| View assigned record | No | Scoped | Assigned | Scoped | Policy | Read-only scope |
| Assign/reassign | No | No | No | Yes | Policy | No |
| Change workflow state | No | Limited | Assigned | Yes | Policy | No |
| View sensitive evidence | No | Explicit grant | Explicit grant | Explicit grant | No by default | No by default |
| View audit events | Own safe events only | No | No | Limited | No | Authorized scope |

Use default-deny authorization. Separate permissions for list, read, download, update, assign, export, close and audit. Do not use broad administrator bypasses for routine record access. Break-glass access, if legally approved, must require a reason, strong authentication, time limitation, alerting and enhanced review.

## 6. Complaint lifecycle

Initial administrative lifecycle:

1. `DRAFT` — citizen is preparing a submission; not visible to staff.
2. `SUBMITTED` — server has validated and persisted the intake.
3. `RECEIVED` — intake queue has accepted it.
4. `UNDER_REVIEW` — authorized intake officer is reviewing.
5. `NEEDS_INFORMATION` — citizen action is requested; only approved details are disclosed.
6. `ASSIGNED` — assigned to an authorized unit/officer.
7. `IN_PROGRESS` — authorized staff have begun work.
8. `RESOLVED` — agency records a permitted outcome.
9. `CLOSED` — closure approved under agency policy.
10. `WITHDRAWN` — citizen withdrawal request accepted where policy permits.
11. `DUPLICATE` / `REFERRED` — restricted administrative outcomes with an explanation suitable for citizen display.

State transitions must be explicit and validated by the backend. Each transition records actor, role, organizational scope, timestamp, reason code, previous state and new state. A transition does not itself establish FIR registration or any legal finding.

## 7. Backend API baseline

Prefix: `/api/v1/islamabad-police`

### Citizen endpoints
- `GET /services` — public service catalogue.
- `POST /complaints` — create an intake record for the authenticated citizen.
- `GET /complaints` — list only the authenticated citizen's own records.
- `GET /complaints/{id}` — owner-checked, citizen-safe projection.
- `POST /complaints/{id}/information` — submit requested additional information.
- `GET /complaints/{id}/events` — citizen-safe timeline only.
- `GET /profile` and `PATCH /profile` — permitted profile fields.

### Officer endpoints
- `GET /staff/me` — effective staff identity, roles and organizational scope.
- `GET /staff/queue` — scoped intake queue.
- `GET /staff/complaints/{id}` — object-authorized staff view.
- `POST /staff/complaints/{id}/triage` — triage decision and reason.
- `POST /staff/complaints/{id}/assignments` — assignment or reassignment.
- `POST /staff/complaints/{id}/transitions` — policy-validated state transition.
- `POST /staff/complaints/{id}/notes` — restricted internal note.
- `GET /staff/reports/summary` — scoped aggregate metrics.

### Platform and operational endpoints
- `GET /health/live` — process liveness only.
- `GET /health/ready` — database and dependency readiness without sensitive details.
- `GET /metrics` — internal network only; no public exposure.

All mutating endpoints require CSRF protection where cookie sessions are used, strict content validation, rate limits, idempotency where retry can duplicate actions, and audit events. Use opaque UUIDs for internal IDs and a separate, non-sequential reference code for citizen tracking. Do not use CNIC as a database key, URL parameter or reference number.

## 8. Initial data model

- `organization_units`: unit ID, parent ID, unit type, display name, active dates.
- `staff_profiles`: identity subject, employee reference, active posting, account status.
- `role_assignments`: staff subject, role, organization unit, validity window, approver.
- `citizen_profiles`: identity subject, verified contact references, language preference; avoid duplicating national identity attributes.
- `complaints`: UUID, citizen subject, reference code, category, description, incident date, generalized location, state, created/updated timestamps.
- `complaint_assignments`: complaint ID, unit, staff subject, assignment actor, dates, reason.
- `complaint_events`: append-only lifecycle event, actor, action, previous/new state, reason, timestamp, correlation ID.
- `citizen_updates`: sanitized messages safe for applicant display.
- `internal_notes`: separately permissioned staff-only notes.
- `document_metadata`: object key, media type, size, checksum, scan state, retention class, uploader and access policy.
- `access_audit_events`: actor, subject record, operation, purpose, result, timestamp, source service, correlation ID.

Use PostgreSQL, migrations and database constraints. Encrypt sensitive fields and backups. Store document binaries in encrypted object storage, not in the relational database. The agency owns and controls its records.

## 9. Security and privacy requirements

- Use an independently maintained OIDC provider after architecture approval; do not treat the repository's custom identity demonstrator as production-ready.
- Require MFA for staff, administrators and privileged actions; prefer phishing-resistant factors where feasible.
- Validate issuer, audience, signature, expiry, nonce, state and PKCE S256. Exact redirect URI allowlists only.
- Use short-lived access tokens, secure refresh-token rotation and tested revocation on every protected resource server.
- Use TLS on every trust boundary, secure cookies, CSRF protection, CSP, HSTS, strict CORS and no tokens in local storage.
- Enforce tenant/agency and organizational-scope checks on every read and write. Test IDOR, privilege escalation and cross-unit access denial.
- Apply file allowlists, content sniffing, size limits, malware scanning, quarantine, encryption and download authorization.
- Never put secrets, access tokens, CNIC, raw evidence, complaint narratives or other sensitive payloads in logs.
- Make security audit records append-only/tamper-evident and export to approved central monitoring.
- Define purpose limitation, retention/deletion, legal hold, correction, disclosure and incident response with the responsible authority.
- Complete a privacy impact assessment, threat model, independent penetration test and formal agency approval before production.

## 10. X-Road boundary

The portals call their agency-owned backend. They do not call other agency databases directly. The Islamabad Police service may later expose a narrowly scoped provider API through its approved X-Road Security Server. X-Road is the exchange transport and trust mechanism, not the business authorization engine. Each service must separately validate consumer identity, permitted purpose, service ACL, exact fields, record-level legal authority and audit obligations.

No inter-agency record disclosure is enabled by this UI prototype.

## 11. Frontend implementation sequence

1. Confirm the design system, accessible layout and bilingual content model.
2. Convert the citizen prototype into a production frontend with a secure OIDC callback and authenticated API client.
3. Implement citizen complaint form with server validation, draft handling, idempotent submission and upload quarantine.
4. Implement citizen-owned list, detail, sanitized timeline and additional-information workflow.
5. Implement officer sign-in, MFA and session timeout.
6. Implement scoped queue, filters, detail workspace, assignment and supervisor review.
7. Add audit visibility and aggregate reports according to permissions.
8. Add Urdu translations, RTL layout, keyboard navigation and accessibility tests.
9. Integrate notification providers only after sender identity, consent/preferences and delivery audit are approved.
10. Add automated unit, integration, accessibility, security and end-to-end tests.

## 12. Acceptance criteria for the first connected pilot

- Citizen can authenticate through approved OIDC and submit a complaint.
- Submission is persisted once and receives a server-generated reference.
- Citizen can list and view only their own submissions.
- Citizen timeline contains only approved public status messages.
- Staff can authenticate with MFA and see only records within authorized scope.
- Intake, assignment and state transitions are validated by backend policy.
- Every sensitive read, export, download and mutation generates an audit event.
- Cross-user, cross-unit and cross-agency access tests are denied by default.
- Documents are quarantined until scanning succeeds and access is authorized.
- No production credentials, official records or live integrations are present in demo.
- Agency, legal, privacy, security and operations owners approve the release evidence.

## 13. Current prototype files

- `apps/agencies/islamabad-police/citizen-portal/` — public-facing UI prototype.
- `apps/agencies/islamabad-police/officer-portal/` — internal workspace UI prototype.

Both prototypes use synthetic content and browser-only interactions. They are not connected to the backend and must not be described as operational portals.