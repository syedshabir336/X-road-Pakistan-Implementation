# Islamabad Police Portal Delivery Backlog

This backlog tracks the citizen and officer portal pilot. Estimates and priorities are planning aids; agency policy and acceptance owners must validate the work.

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
- [x] Create agency-owned FastAPI service at `apps/agencies/islamabad-police/api/`.
- [x] Add dependencies, Dockerfile, liveness/readiness health endpoints and environment contract.
- [x] Add PostgreSQL connection configuration, Alembic baseline migration and isolated SQLite test database.
- [x] Add server-generated request correlation IDs and structured redacted access logging (no query strings, headers, identity claims or bodies).
- [x] Add OIDC RS256 JWT validation against configured issuer, JWKS and audience (fail-closed; no demo identity mode).
- [x] Add default-deny role checks and agency/unit claim validation.
- [x] Add automated RS256 token-validation tests for valid signatures, tampered signatures, expired tokens, wrong issuer/audience, agency and malformed scope claims.

## Sprint 2 — Complaint intake and citizen ownership
- [x] Add complaint and complaint-event models plus initial migration.
- [ ] Add approved service catalogue endpoint.
- [x] Add authenticated complaint submission with server-side validation.
- [x] Generate opaque UUID and server-issued non-sequential reference.
- [x] Add citizen-owned complaint list and detail endpoints.
- [x] Add citizen-safe timeline endpoint with internal notes, staff identities and unit names excluded.
- [x] Add public service catalogue endpoint.
- [x] Add citizen-scoped idempotency key support for submission retries (retention/expiry policy remains a production decision).
- [x] Add tests for cross-citizen detail/timeline denial and agency-wide intake permission.

## Sprint 3 — Citizen portal integration
- [ ] Add OIDC Authorization Code + PKCE S256 flow in the citizen portal.
- [ ] Add callback state/nonce validation and secure session handling.
- [ ] Add authenticated API client with no token storage in localStorage.
- [ ] Connect complaint submission and server response.
- [ ] Connect applicant-owned list/detail and safe timeline.
- [ ] Add error, loading, empty and retry states.
- [ ] Add accessibility and keyboard navigation checks.

## Sprint 4 — Officer identity, scope and queue
- [x] Add staff queue and complaint detail endpoints with signed organizational-unit scope checks.
- [x] Add unassigned intake queue protected by a separate signed agency-wide permission claim.
- [ ] Add authoritative staff profile, organizational-unit and role-assignment provisioning.
- [ ] Confirm staff MFA policy through the approved identity provider.
- [ ] Add effective staff context endpoint.
- [ ] Run object-level authorization tests across units and roles.
- [ ] Add staff session idle timeout and reauthentication for sensitive actions.

## Sprint 5 — Triage, assignment and supervision
- [x] Add explicit administrative status-transition policy.
- [x] Add supervisor/unit-admin assignment endpoint limited to signed unit scopes.
- [ ] Add supervisor review and return-for-information flow.
- [ ] Add restricted internal notes separate from citizen-visible messages.
- [x] Record submission, assignment and status events in the complaint event table.
- [ ] Add tamper-evident audit storage and events for read, export and download.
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

## Current validation state

API tests cover citizen ownership, detail/timeline denial, staff unit scope, assignment, status workflow, explicit agency-wide intake permission and OIDC RS256 validation (valid signature, tampering, expiry, issuer, audience, agency and scope claims). CI execution status is tracked in the pull request checks. The Docker image and PostgreSQL migration have also not been built or run here. Do not treat the implementation as production-ready.

## Definition of done

A backlog item is done only when implementation, automated tests, authorization tests, documentation, migration/rollback where relevant, security review and acceptance evidence are complete. UI-only changes must never imply backend capability.
