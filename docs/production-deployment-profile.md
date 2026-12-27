# Hardened production deployment profile

**Decision status: proposed architecture; not approved for deployment.**  
**Release status: NO-GO.** This document defines the minimum design and verification work for issue #79. It does not claim that the project currently has a production-ready runtime.

## 1. Runtime decision and scope

The proposed target is a managed Kubernetes environment in an authority-approved hosting boundary. This is a design direction, not a provider selection. The repository owner cannot authorize a government hosting environment, network connection, data controller, or processing of official records. Before implementation, the responsible authorities must approve the hosting provider, region/data residency, cluster ownership, ingress, registry, KMS/HSM, database service, network connectivity, service ownership, and operating model.

Root-level Compose files remain local/demo assets. They must not be repurposed as production deployment manifests. A production profile is kept separately under `deploy/production/`; that directory deliberately contains no deployable manifests until the runtime and trust boundaries are approved.

## 2. Architecture and trust boundaries

```mermaid
flowchart TB
  subgraph EXT["External trust boundary"]
    CLIENT["Authorized agency clients / users"]
    EDGE["Approved WAF / ingress\nTLS 1.2+ · rate/body limits"]
  end
  subgraph CLUSTER["Private managed Kubernetes boundary"]
    subgraph APP["Application namespace"]
      GW["API gateway / policy enforcement"]
      IDP["Approved OIDC provider\nMFA · client auth · key rotation"]
      SVC["Agency APIs / X-Road adapters"]
    end
    subgraph DATA["Restricted data boundary"]
      DB[("Private managed databases")]
      AUDIT[("Tamper-evident audit sink")]
    end
    subgraph OPS["Restricted operations boundary"]
      SECRETS["External secrets + KMS/HSM"]
      OBS["Monitoring / SIEM"]
      REG["Verified image registry"]
    end
  end
  XROAD["Approved X-Road security servers / agency networks"]
  CLIENT --> EDGE --> GW
  GW --> IDP
  GW --> SVC
  SVC --> DB
  GW --> AUDIT
  SVC --> AUDIT
  SVC <--> XROAD
  SECRETS --> IDP
  SECRETS --> SVC
  REG --> APP
  APP --> OBS
  AUDIT --> OBS
```

All arrows represent explicitly authorized flows, not permissive network reachability. No database, management interface, Kubernetes API, signing key, or audit store is internet-facing. The ingress is the only intended public edge, and even that requires formal approval and a threat-model review. X-Road connectivity must terminate through approved security servers and documented service contracts; do not create direct cross-agency database access.

## 3. Environment separation and fail-closed configuration

Maintain isolated development, staging, and production accounts/projects/clusters, registries, databases, identities, signing keys, and secrets. Production must not inherit `.env.example`, Compose defaults, demo seed data, test CA material, sample credentials, TEST member identities, debug flags, or local HTTP issuer URLs.

A production release must fail closed when any required value is absent or unsafe. Required configuration includes:

- canonical HTTPS issuer and exact allowed redirect/callback origins;
- production signing-key reference from approved KMS/HSM (never a PEM/private-key literal in an environment variable or manifest);
- database endpoint, TLS verification, least-privilege database identity, and encrypted backup policy;
- external secret references for workload credentials, with rotation metadata;
- explicit X-Road instance/member/subsystem identifiers and approved service endpoints;
- explicit allowed origins, trusted proxy addresses, ingress hosts, and rate/size/timeout limits;
- audit destination, retention policy, time synchronization, monitoring and alert routing;
- resource requests/limits, replica/availability policy, probes, disruption budgets, and autoscaling bounds.

Startup validation must reject empty secrets, known demo values, test identities/certificates, non-HTTPS public issuer URLs, wildcard redirect origins, wildcard CORS, and missing TLS verification. It must never silently fall back to a demo credential or permissive authorization mode. Keep configuration schema validation and negative tests in the application startup path.

## 4. Workload and network hardening

Every workload must use a non-root UID/GID, read-only root filesystem where feasible, `allowPrivilegeEscalation: false`, dropped `ALL` capabilities, seccomp `RuntimeDefault`, and explicit CPU/memory requests and limits. Do not use privileged containers, host namespaces, hostPath mounts, host ports, or broad service accounts. Mount writable paths only as bounded, explicitly declared ephemeral volumes.

Apply default-deny ingress and egress NetworkPolicies. Allow only documented flows: ingress to gateway; gateway to required APIs/identity provider; workloads to their own data services, approved X-Road endpoints, secrets/KMS, audit and telemetry. Egress to arbitrary internet destinations must be denied; allowlist required registry and update endpoints through controlled egress. Use separate identities and policies per service rather than a shared application identity.

Databases must use private endpoints and must not be exposed through NodePort, LoadBalancer, hostPort, or public ingress. Use encrypted connections, database-level least privilege, private backups, encryption at rest, and tested point-in-time recovery.

## 5. Image and software supply chain

- Build images in CI from reviewed source; use minimal supported base images and multi-stage builds.
- Pin every runtime image to an immutable `sha256` digest; mutable tags (including `latest`) are prohibited.
- Generate an SPDX or CycloneDX SBOM for each image and retain it with the release.
- Generate build provenance and sign images/attestations with an approved identity.
- Verify signature, provenance, repository, workflow, and digest before promotion/admission.
- Scan source dependencies, secrets, IaC/Kubernetes manifests, and built images. Block critical findings; block high findings unless a named risk owner records a time-bounded exception and compensating control.
- Rebuild promptly when base images or critical dependencies are fixed. Do not deploy an image with an expired or unverified provenance record.

The repository currently has no approved production image digests or verified provenance. Do not substitute a tag or invent a digest to make a manifest appear complete.

## 6. Edge, TLS, and API controls

Terminate TLS only at an approved ingress/gateway with managed certificates and automated renewal. Prefer TLS 1.3 and require TLS 1.2 minimum; disable obsolete protocols and weak cipher suites. Re-encrypt internal connections across trust boundaries and validate peer certificates. Never accept invalid certificates or fall back to plaintext.

Apply strict host and origin allowlists, HSTS after HTTPS validation, content/security headers where applicable, request and response size limits, bounded timeouts, connection limits, per-client rate limits, abuse detection, and safe error responses. Trust forwarded headers only from known ingress addresses. Health endpoints must reveal no secrets or internal topology. Separate liveness from readiness and avoid exposing management probes publicly.

## 7. Observability, resilience, and operations

Emit structured, correlated audit events for authentication, authorization decisions, privileged operations, client/key/certificate lifecycle, sensitive data access, and administrative changes. Exclude passwords, tokens, recovery codes, private keys, and unnecessary payloads. Send logs to an access-controlled, tamper-evident destination with approved retention and alerting.

Define service-level indicators and objectives, on-call ownership, alert thresholds, patch SLAs, vulnerability response, certificate/key rotation, backup/restore, incident response, and disaster recovery. Agree RTO/RPO with service owners and demonstrate restore/failover against those targets before approval. Use readiness/liveness probes, disruption budgets, capacity limits, autoscaling bounds and graceful shutdown. A rollback must restore a known-good signed image and compatible schema; database rollback must use a tested forward-fix/restore plan, not an untested destructive downgrade.

## 8. Staged deployment and rollback runbook

1. **Authorize:** obtain written hosting, network, data-controller, privacy, legal, and security approvals. Confirm synthetic-only test scope.
2. **Build:** create a release from a reviewed commit; produce SBOM and provenance; sign and scan all images; record immutable digests.
3. **Validate:** run unit/integration, policy, API, authorization, negative access, migration, backup/restore, load, and security tests in isolated staging.
4. **Review:** independent reviewer verifies architecture, threat boundaries, scan reports, secrets references, image attestations, network policy, and operational evidence.
5. **Deploy staging:** promote the exact signed digest to staging using least-privilege deployment identity. Confirm health/readiness, audit delivery, alerting, and no public data-plane exposure.
6. **Exercise rollback:** deploy a prior known-good signed release in staging; verify application health, schema compatibility, audit continuity, and recovery objectives. Record evidence and timings.
7. **Go/no-go:** release authority records each gate, residual risk, approver, date, and rollback owner. Any unmet or unverified gate means NO-GO.
8. **Production promotion:** only after all approvals, promote the exact tested artifact with change record, monitoring coverage, on-call staff, and rollback operator present. No production deployment is authorized by this document.

### Rollback triggers

Rollback or stop promotion on failed readiness, elevated 5xx/latency, authentication/authorization regression, unexpected egress, missing audit events, integrity mismatch, critical/high security alert, failed backup/restore verification, or violation of an approved service objective. Preserve evidence, revoke affected workload credentials if compromise is suspected, and follow the incident plan. Do not roll back blindly across incompatible database migrations.

## 9. Evidence checklist for issue #79

- [ ] Architecture and trust-boundary diagram reviewed by independent security/architecture reviewer.
- [ ] Hosting/runtime and data residency formally approved; provider and network boundaries recorded.
- [ ] Production manifests/profile distinct from local/demo Compose and validated by admission policy.
- [ ] Startup configuration rejects missing/unsafe settings; negative tests cover demo defaults.
- [ ] Images pinned by digest; SBOM, signed provenance and signature verification retained.
- [ ] SAST, dependency, secret, container and IaC scans run with severity gates; findings triaged.
- [ ] Non-root/read-only/capability/seccomp/resource/network/egress controls verified in staging.
- [ ] TLS, ingress, body/time limits, headers, rate limiting and probes tested.
- [ ] No demo accounts, test CA/certificates, debug endpoints, published dev ports or example credentials in production.
- [ ] Staging deployment and rollback exercise completed with synthetic data; logs, timings and approvals attached.
- [ ] Legal, privacy, security, operational and service-owner approvals recorded.

## 10. Current decision

**NO-GO.** This repository is a synthetic-data proof of concept. No hosting authority, provider, production registry, key-management service, live agency connection, data-processing authorization, independent assurance report, or staged deployment evidence is established here. The directory `deploy/production/` intentionally has no deployable manifest. Do not use real citizen data or represent this project as an official government service. See [production readiness gate](production-readiness-gate.md).
