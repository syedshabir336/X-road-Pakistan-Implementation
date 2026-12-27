# Production readiness gate

**Status: NOT PRODUCTION READY — deployment is blocked.**

This document is a release gate, not a claim of compliance or certification. Passing the repository CI suite does not establish security, resilience, legal authority, operational readiness, or suitability for government or health information. The current system is an independent synthetic-data proof of concept. It is not an official government service and must not process real citizen, identity, education, business, civil-registration, or health records.

A production deployment must not be approved until every applicable gate below has an accountable owner, implementation evidence, independent review, and a recorded approval. A checked box means evidence has been reviewed, not merely that a configuration option exists.

## Current known blockers

- [ ] **No production deployment profile or hardened deployment pipeline.** The root Compose files are local development/demo topology. They include demo defaults (including a local database password), localhost HTTP issuer values, published local ports, test X-Road identities and a test CA. Do not expose this topology to a public or government network.
- [ ] **Identity provider is project-built and not independently assessed.** The provider has not been independently OIDC/OAuth conformance-tested, penetration-tested, or threat-model reviewed. A custom identity provider is a high-risk component; production use requires an independent architecture decision and specialist assessment.
- [ ] **Central revocation is not uniformly enforced.** Departmental introspection adapters are optional and disabled by default. Only the documented adapters call introspection; other APIs retain local JWT validation and token-expiry revocation semantics. A deployment cannot claim immediate global revocation until every protected resource server is inventoried, migrated, tested, and configured fail-closed.
- [ ] **Machine identity and authorization remain incomplete.** Several X-Road/service-to-service paths still rely on existing trust controls. Complete per-service identities, narrowly scoped audiences/permissions, certificate lifecycle, caller authorization, and negative cross-tenant tests are required.
- [ ] **High availability and disaster recovery are not implemented or proven.** The current SQLite-backed identity provider and demo volumes are not a production HA/backup/restore design. No recovery-time or recovery-point objectives have been demonstrated.
- [ ] **Production secrets and cryptographic key management are not integrated.** Production-grade secret storage, HSM/KMS-backed signing-key custody, automated and audited rotation, emergency key compromise procedures, and tested restore of encrypted data/key material are required.
- [ ] **Privacy, legal authority, and data governance are not established.** There is no authorization to process official records. Purpose limitation, lawful basis, data minimization, retention/deletion, data-subject rights, inter-agency agreements, health-data safeguards, and independent privacy impact assessment must be established by the responsible authorities.
- [ ] **Independent security assurance is absent.** No documented threat model, penetration test, software supply-chain assessment, vulnerability-management SLA, or formal risk acceptance is supplied by this repository.

## Release gates

### 1. Governance, scope, and privacy

- [ ] Obtain written authorization from each responsible data controller, system owner, and network/security authority. Repository ownership or public availability is not authorization.
- [ ] Define data-controller/processor roles, lawful purpose, data categories, data residency, retention, deletion, correction, disclosure, and breach-notification requirements.
- [ ] Complete a privacy impact assessment and data-protection review, including sensitive identity and health-data risks.
- [ ] Keep synthetic fixtures isolated. Prove production data cannot be loaded from demo seed files or copied from development environments.
- [ ] Approve an inter-agency agreement and service catalogue for every data exchange, including permitted purpose, fields, legal basis, caller identity, and audit obligations.

### 2. Identity, authentication, and authorization

- [ ] Prefer a mature, independently maintained OIDC provider unless a documented architecture decision justifies operating this custom provider. If retained, complete independent protocol conformance and security assessments.
- [ ] Enforce TLS 1.2+ (prefer TLS 1.3) on every external and internal trust boundary; validate certificates and prohibit plaintext fallback.
- [ ] Enforce PKCE S256, exact redirect URI matching, secure browser session/cookie settings, CSRF protections, and strict issuer/audience/algorithm/key validation.
- [ ] Require phishing-resistant MFA for privileged and sensitive access where feasible; define recovery, enrollment, lost-factor, help-desk verification, and emergency access procedures.
- [ ] Inventory every protected endpoint and map it to an explicit role/attribute policy. Default deny; test horizontal/vertical privilege escalation and object-level authorization.
- [ ] Register unique confidential clients per workload. Store high-entropy secrets in a secret manager, rotate them, scope them narrowly, and prohibit shared credentials.
- [ ] Complete the service-to-service model: workload identity, audience restriction, least-privilege scopes/claims, credential rotation, replay resistance, and authorization of the X-Road member/subsystem identity.
- [ ] Enable fail-closed introspection (or an independently reviewed equivalent) on every API requiring immediate revocation. Test revoked, disabled, expired, wrong-audience, wrong-client, and unavailable-provider cases.
- [ ] Document any revocation propagation delay. If caching is introduced, establish and test a strict maximum stale-authorization interval.

### 3. Cryptography and secrets

- [ ] Use a managed KMS/HSM for production signing keys; private keys must not be stored in ordinary container volumes or source-controlled configuration.
- [ ] Separate keys by environment and purpose. Establish key generation, access approval, rotation, overlap, revocation, backup, recovery, and compromise runbooks.
- [ ] Store passwords with a reviewed password-hashing configuration and benchmark it against the production hardware and threat model.
- [ ] Encrypt sensitive data in transit and at rest, including database backups, logs where applicable, and exported files. Define key ownership and rotation.
- [ ] Scan repository history, container images, build logs, and runtime configuration for leaked credentials. Rotate any exposed credential; deleting it from the current tree is insufficient.

### 4. Infrastructure and application security

- [ ] Replace demo Compose deployment with an approved orchestrated deployment (or a separately reviewed hardened Compose deployment for a tightly controlled environment).
- [ ] Use immutable, digest-pinned images from a controlled registry; produce SBOMs, sign images, verify provenance, and scan OS/application dependencies.
- [ ] Run containers as non-root with read-only root filesystems where feasible, dropped Linux capabilities, seccomp/AppArmor, resource limits, and restricted egress.
- [ ] Segment networks by trust zone. Databases, identity provider, management interfaces, X-Road administration, and application APIs must not be publicly reachable.
- [ ] Remove test CA, test certificates, demo accounts, sample passwords, debug endpoints, and development documentation credentials from production images/configuration.
- [ ] Add rate limits, request/body limits, timeouts, safe error handling, security headers, abuse detection, and protection against brute force and resource exhaustion.
- [ ] Apply database least privilege, schema migration controls, connection encryption, backup encryption, and tested point-in-time recovery.
- [ ] Define patch SLAs for critical/high vulnerabilities and a process for emergency remediation.

### 5. Audit, monitoring, and incident response

- [ ] Emit structured security events for authentication, MFA, authorization denials, administrative changes, token/client/key lifecycle, consent changes, and sensitive record access.
- [ ] Keep audit logs tamper-evident, access-controlled, time-synchronized, retained according to policy, and exportable to a monitored central platform.
- [ ] Never log passwords, raw access/refresh tokens, MFA secrets, recovery codes, private keys, or unnecessary sensitive payloads.
- [ ] Define service-level indicators, availability and latency objectives, alert thresholds, on-call ownership, and escalation paths.
- [ ] Exercise incident playbooks for account compromise, signing-key compromise, confidential-client compromise, data exposure, insider misuse, ransomware, and X-Road trust/certificate compromise.
- [ ] Conduct and record backup restoration, regional/site recovery, key recovery, and failover exercises against approved RTO/RPO objectives.

### 6. Independent verification and release approval

- [ ] Complete a threat model covering citizen, staff, administrator, service workload, insider, compromised department, and infrastructure attacker scenarios.
- [ ] Obtain independent penetration tests of the OIDC provider, each exposed API, portals, X-Road topology, deployment, and authorization boundaries. Retest all critical/high findings.
- [ ] Run SAST, dependency, secret, container, IaC, DAST, API fuzzing, and software supply-chain checks in CI; block release on policy-defined findings.
- [ ] Add end-to-end tests for cross-department authorization, tenant isolation, consent, audit completeness, revocation, key rotation, backup restore, and failure-mode behavior.
- [ ] Complete load, soak, failover, chaos/fault-injection, and capacity tests using production-like infrastructure and synthetic data.
- [ ] Obtain formal security, privacy, legal, operational, and service-owner sign-off. Record residual risks and named risk acceptors.
- [ ] Perform a staged pilot with synthetic or explicitly authorized minimum-risk data, monitored rollback, and a documented go/no-go decision before any broader use.

## CI interpretation

Repository CI checks selected code boundaries, Compose configuration, and automated component tests. A scheduled CodeQL security-analysis workflow and Dependabot update monitoring have also been added; their successful execution and findings review must be verified for each release. These controls are useful but are not a complete SAST, dependency, secret, container, IaC, DAST, fuzzing, or supply-chain assurance programme, and they are not evidence that the gates above are complete. A green workflow must never be described as production approval, OIDC certification, security certification, or authorization to process government data.

## Required evidence register

For each gate, maintain an evidence record outside this checklist with: control ID, accountable owner, implementation reference, test/assessment report, date, reviewer, finding severity, remediation status, and explicit risk acceptance where applicable. Reassess after material architecture, dependency, data-purpose, or threat changes.

**Release decision: NO-GO until all applicable gates are evidenced and formally approved by the responsible authorities.**
