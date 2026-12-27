# Production deployment profile — not deployable

**Release status: NO-GO.** This directory is reserved for the separately reviewed production deployment profile. It intentionally contains no deployable manifests yet.

The repository's root `compose.yaml` and `compose.dev.yaml` are demonstration/development assets. They are not production profiles. Do not copy them into a public or government environment, and do not add production credentials or citizen data here.

## Target runtime decision

The proposed target is a managed Kubernetes service operated in an authority-approved environment, subject to a formal architecture decision and procurement/security review. No cloud, hosting provider, region, cluster, ingress controller, service mesh, registry, KMS/HSM, or government network has been selected or authorized. This proposal is not a deployment approval.

A future implementation must include, at minimum:

- private cluster control plane and private worker networking;
- separate namespaces and network policies for ingress, identity, application workloads, data services, and operations;
- approved external ingress with TLS 1.2+, strict host allowlists, request/body limits, timeouts, security headers and rate limits;
- private managed database endpoints, encrypted storage/backups, tested restore and approved RPO/RTO;
- external secrets integration backed by an approved KMS/HSM; no secret literals in manifests;
- non-root containers, read-only root filesystems, dropped capabilities, seccomp RuntimeDefault, resource requests/limits and restricted egress;
- digest-pinned images, SBOM, signed provenance, signature verification, vulnerability gates and an approved registry;
- separate dev/staging/prod accounts and identities, auditable deployment approvals, and tested rollback.

## Admission policy

Before any deployable YAML is added, it must pass:

```sh
python scripts/check_production_manifests.py
python -m unittest discover -s tests/production -v
```

The checker rejects floating/non-digest images, privileged or root containers, privilege escalation, writable root filesystems, added capabilities, host networking/ports/paths, and externally exposed Kubernetes Services. It also requires pod/container hardening controls on workload manifests.

A passing static policy check is necessary, not sufficient. Kubernetes admission policy (for example, an authority-approved Pod Security Admission baseline/restricted policy plus image-signature verification) must independently enforce these controls at runtime.

## Promotion rule

Only reviewed, tested manifests for an approved target environment may be added here. Keep environment-specific values external and secret-free. A successful CI run does not authorize deployment. See [the production deployment profile and runbook](../../docs/production-deployment-profile.md) and [the release gate](../../docs/production-readiness-gate.md).
