# ADR 0001: Replace the prototype OIDC provider before production

- **Status:** Accepted as a migration requirement; implementation and product selection remain pending.
- **Date:** 2026-12-27
- **Scope:** Federal OIDC provider and every relying-party service in this repository.

## Context

The repository currently includes a custom OIDC provider in `apps/federal/oidc-provider`. It implements authorization-code flow with PKCE, JWT signing/JWKS, refresh tokens, client credentials, introspection, revocation, MFA, and local administration. The implementation is useful for synthetic-data development and protocol experiments, but it is not an independently maintained identity platform and must not become the production trust anchor.

The current provider is backed by SQLite and filesystem-managed signing keys. Its startup is deliberately blocked when `OIDC_ENVIRONMENT=production`. The demo Compose topology also contains SQLite-backed services, local credentials, and development-oriented X-Road components. Passing repository CI does not change these constraints.

## Decision

Production deployment **must not use the custom provider**. Before any production pilot, select and deploy a mature, maintained OIDC identity platform with documented security lifecycle, supported HA/database deployment, supported key-management integration, security updates, audit capabilities, and operational support.

Keycloak is the initial candidate for a technical evaluation, not an approved or preselected production dependency. The final platform decision requires a documented proof of concept and security/operations review. A managed identity service may be considered if data residency, jurisdiction, procurement, availability, contractual, and sovereignty requirements are satisfied.

The custom provider remains development/test-only. Do not remove its production startup guard or describe it as production-ready.

## Required compatibility inventory

Before implementation, produce a machine-readable inventory of every relying party and service identity, including:

- Exact issuer and discovery/JWKS URLs expected by each client.
- Client IDs, client type (public/confidential/service), redirect URIs, logout URIs, and allowed grant types.
- Required scopes, audiences, roles, custom claims, and claim-to-authorization mappings.
- Whether the service validates JWTs locally, calls introspection, or both.
- Introspection/revocation endpoint use, authentication method, timeout, failure behavior, and cache policy.
- MFA requirements, privileged-role policy, account lifecycle, service-account ownership, and credential rotation.
- Existing user and service-account provisioning sources, audit requirements, and recovery procedures.

Do not infer that every API enforces introspection. Maintain an explicit per-service enforcement matrix and test each relying party.

## Migration sequence

1. **Inventory and baseline:** enumerate all clients, redirect URIs, claims, roles, scopes, service identities, token validation paths, and current authorization decisions. Capture automated contract tests against the current synthetic provider.
2. **Select and threat-model:** evaluate candidate platforms against the requirements above, supported versions, security advisories, HA/backup/restore, database support, key custody, audit export, and operational ownership. Record the threat model and decision.
3. **Build isolated test realm/tenant:** configure a non-production issuer, TLS, clients, exact redirect allowlists, audiences, scopes, role mappings, service identities, MFA policy, and least-privilege administrators. No production secrets or real citizen data.
4. **Compatibility adapter:** update one relying party at a time to use standards-based discovery, JWKS validation, issuer/audience checks, and the selected revocation/introspection model. Avoid broad issuer or audience wildcards. Keep service-specific credentials separate and rotate them.
5. **Identity migration:** do not export or attempt to recover plaintext passwords. Re-provision service identities with new secrets/certificates. For human accounts, use a verified identity-linking and credential-reset/enrolment process with accountable operators. Preserve immutable subject mapping and audit history without copying unnecessary personal data.
6. **Security and resilience tests:** test authorization-code + PKCE, redirect validation, state/nonce, token issuer/audience/expiry, key rotation and overlap, refresh-token rotation/replay, logout/revocation, disabled users, MFA enrolment/recovery, client-credential isolation, brute-force controls, outage/fail-closed behavior, backup restore, and audit completeness.
7. **Controlled cutover:** use synthetic users and a documented change window. Do not accept tokens from both issuers indefinitely. Define a short, explicit overlap only if security review approves it; otherwise force re-authentication. Revoke old credentials and signing trust at cutover.
8. **Rollback and retirement:** document a tested rollback that does not re-enable the prototype as a production authority. Retire the custom provider from production paths after acceptance; retain it only as a clearly labelled test fixture if needed.

## Acceptance criteria

This ADR is not complete until all of the following have evidence:

- Platform selection, ownership, support lifecycle, and security review are approved.
- All relying parties and service identities are inventoried; no unknown client remains.
- Contract and negative tests pass for every relying party against the replacement issuer.
- Authorization decisions are equivalent or intentionally changed and independently reviewed.
- Signing keys are held and rotated through an approved KMS/HSM or equivalent supported key-management service.
- HA, database backups, point-in-time recovery, restore drills, monitoring, alerting, incident response, and disaster recovery are tested.
- Human-account migration and service-credential rotation are completed with auditable procedures.
- No production workload trusts the prototype issuer.
- Privacy, legal, data-residency, procurement, and operational approvals are documented where applicable.

## Consequences

- The custom provider can continue supporting local synthetic-data development, but it is not a production option.
- Migration is a cross-service change and cannot be safely completed by swapping a container image alone.
- Issuer, subject, audience, role, scope, and introspection behavior changes may break relying parties; contract tests and staged migration are mandatory.
- This ADR does not authorize deployment, real-data processing, or any government integration.
