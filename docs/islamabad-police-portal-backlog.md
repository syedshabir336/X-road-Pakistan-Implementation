# Islamabad Police Portal Delivery Backlog

This backlog is the first implementation increment for the citizen and officer portal pair. Estimate and priority are planning aids; agency policy and acceptance owners must validate the work.

## Sprint 0 — UI baseline and product decisions
- [x] Add browser-only citizen portal prototype.
- [x] Add browser-only officer workspace prototype.
- [x] Mark both prototypes synthetic-only and non-operational.
- [x] Document target routes, data model, API boundary and authorization rules.
- [ ] Confirm official service catalogue and citizen-safe status language with agency owners.
- [ ] Confirm Urdu translation and RTL review process.
- [ ] Confirm the approved identity provider and staff MFA policy.
- [ ] Confirm data controller, lawful purpose, retention and privacy review owners.

## Sprint 1 — Backend service skeleton
- [ ] Create `apps/agencies/islamabad-police/service/` as a department-owned FastAPI application.
- [ ] Add pinned dependencies, Dockerfile, health endpoints and environment contract.
- [ ] Add PostgreSQL connection, Alembic migrations and test database.
- [ ] Add request correlation IDs and structured redacted logging.
- [ ] Add OIDC JWT validation middleware using a supported library and configured issuer/JWKS/audience.
- [ ] Add policy/authorization module with default-deny behavior.
- [ ] Add unit tests for invalid, expired, wrong-issuer and wrong-audience tokens.

## Sprint 2 — Complaint intake and citizen ownership
- [ ] Add complaint and complaint-event models/migrations.
- [ ] Add category/service catalogue endpoint.
- [ ] Add authenticated complaint submission with server-side validation.
- [ ] Generate opaque UUID and non-sequential citizen reference server-side.
- [ ] Add citizen list/detail endpoints with subject ownership checks.
- [ ] Add idempotency key support for submission retries.
- [ ] Add tests for cross-citizen object access denial.

## Sprint 3 — Citizen portal integration
- [ ] Add OIDC Authorization Code + PKCE S256 flow.
- [ ] Add callback state/nonce validation and secure session handling.
- [ ] Add authenticated API client with no token storage in localStorage.
- [ ] Connect complaint submission and server response.
- [ ] Connect applicant-owned list/detail and safe timeline.
- [ ] Add error, loading, empty and retry states.
- [ ] Add accessibility and keyboard navigation checks.

## Sprint 4 — Officer identity, scope and queue
- [ ] Add staff profile, organizational units and role assignments.
- [ ] Add MFA policy through the approved identity provider.
- [ ] Add effective staff context endpoint.
- [ ] Add scoped intake queue and complaint detail endpoints.
- [ ] Add object-level authorization tests across units and roles.
- [ ] Add staff session idle timeout and reauthentication for sensitive actions.

## Sprint 5 — Triage, assignment and supervision
- [ ] Add explicit state-transition policy.
- [ ] Add triage and assignment endpoints.
- [ ] Add supervisor review and return-for-information flow.
- [ ] Add restricted internal notes separate from citizen-visible messages.
- [ ] Add append-only complaint event history.
- [ ] Add audit events for read, assignment, transition, export and download.
- [ ] Add concurrency and idempotency tests.

## Sprint 6 — Documents, notifications and reporting
- [ ] Add quarantined object-storage upload workflow.
- [ ] Add file allowlist, size limits, malware scan and checksum verification.
- [ ] Add access-controlled download and retention metadata.
- [ ] Add notification preferences and delivery status.
- [ ] Add aggregate reports with organizational scope and disclosure thresholds.
- [ ] Add operational metrics and alerts without sensitive payloads.

## Sprint 7 — Assurance and pilot
- [ ] Threat model citizen, officer, supervisor, insider and compromised service scenarios.
- [ ] Complete privacy impact assessment and legal authority review.
- [ ] Complete independent penetration testing and remediate critical/high findings.
- [ ] Test backup restore, revocation, failover and audit export.
- [ ] Complete agency workflow UAT using synthetic data.
- [ ] Record formal legal, privacy, security, operations and agency go/no-go approvals.

## Definition of done

A backlog item is done only when implementation, automated tests, authorization tests, documentation, migration/rollback where relevant, security review and acceptance evidence are complete. UI-only changes must never imply backend capability.