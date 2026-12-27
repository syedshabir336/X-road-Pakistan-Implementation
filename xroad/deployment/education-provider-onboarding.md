# Education provider — X-Road onboarding and acceptance runbook

**Status:** operator procedure for a proposed, standalone development trust domain.  
**Data:** synthetic records only.  
**Not a production approval:** completing this checklist does not establish legal authority, production readiness, or permission to process real personal data.

This runbook assumes the dedicated education provider topology in `compose.yaml`: SS4 reaches the Nginx mTLS ingress over `xroad-network`; the ingress alone reaches the education API over the private `education-provider-backend` network. It does not connect to an existing Pakistani government framework or external registry.

## 1. Roles and separation of duties

Assign named people and record approvals before changing a shared environment.

| Role | Responsibility |
| --- | --- |
| Trust-domain authority | Approves the standalone instance, member classes, naming rules, governance, and trust-anchor publication. |
| Central Server administrator | Configures member classes and registers members/subsystems in the project-owned instance. |
| Provider Security Server administrator | Operates SS4, keys, authentication/TLS certificates, service provider registration, and ACLs. |
| Education service owner | Owns the API contract, data classification, purpose policy, retention, and service lifecycle. |
| Security operator | Reviews network boundaries, certificate trust, secrets, logs, incident response, and recovery. |
| Consumer owner | Operates an independently registered consumer Security Server and documents its permitted purpose. |

For a real deployment, do not let one person silently approve governance, issue trust material, grant service access, and validate their own access.

## 2. Stage 0 — design and governance gate

- [ ] Approve the standalone X-Road instance name and operating authority. The repository currently proposes `PAKISTAN-FUTURE`; it is not registered.
- [ ] Approve the member-class codes `GOV`, `PROV`, and `EDU` for the future Central Server.
- [ ] Approve member codes, subsystem ownership, naming, uniqueness, and lifecycle procedures using `xroad/registry/members.json` as a proposal only.
- [ ] Define who may operate the Central Server, Security Servers, certification services, trust anchors, and archives.
- [ ] Approve certificate issuance, renewal, revocation, compromise response, and trust-anchor rollover procedures.
- [ ] Approve service onboarding, consumer ACL review, change control, audit access, incident response, backup, and disaster recovery.
- [ ] Complete threat modelling, privacy impact assessment, data classification, retention, and records-management review.
- [ ] Establish a documented legal basis and data-sharing agreement before any real data exchange. Technical X-Road membership is not legal permission to disclose data.

**Stop condition:** do not proceed to real-data use if governance, accountable owners, legal basis, or security/privacy approval is absent.

## 3. Stage 1 — prepare a local synthetic environment

1. Review the pinned X-Road versions in `compose.yaml` and the compatibility/support status of every image before use.
2. Create an untracked `.env` file. Set a unique high-entropy `EDUCATION_XROAD_INGRESS_TOKEN` (at least 32 characters); use a secret manager for shared environments.
3. Set a unique `XROAD_TOKEN_PIN` for this local test environment. Do not reuse the repository's demonstration fallback PIN in a shared environment.
4. Provision the three ingress files in `secrets/education-xroad-ingress/` as described in `deploy/xroad-education-ingress/README.md`. Never commit private keys, certificates, PINs, or tokens.
5. Confirm the certificate SAN matches the provider URL configured in SS4, the certificate is valid for server authentication, and the configured CA is the narrowly scoped CA intended for SS4's client-auth certificate.
6. Run the local preflight and resolve every failure before startup:

   ```bash
   bash scripts/preflight_xroad_education.sh
   ```

   The check rejects the demonstration SS4 PIN and validates required files, key matching, certificate dates, the expected ingress DNS SAN, and Compose interpolation. It is not a certificate-chain, EKU, revocation, SS4 registration, or end-to-end test.
7. Start the dedicated profile:

   ```bash
   docker compose --profile xroad-education-ingress up --build -d education-registry-api education-xroad-ingress ss4
   ```

8. Check container health and logs. The API must not have a published host port; the ingress must not have a published host port; SS4 management ports must remain bound to loopback.
9. Confirm the API is attached only to `education-provider-backend`, SS4 only to `xroad-network`, and ingress to both. Do not attach SS4 to the private API network.

Useful local checks:

```bash
docker compose --profile xroad-education-ingress ps
docker network inspect pakgov-education-provider-backend
docker network inspect pakgov-xroad-network
docker inspect pakgov-synthetic-education-registry
docker inspect pakgov-education-xroad-ingress
docker inspect pakgov-xroad-ss4-education
```

These commands inspect local container state; they do not prove X-Road trust or service registration.

## 4. Stage 2 — establish the standalone trust domain

Perform these steps using the supported administration interfaces and current operator manuals for the exact deployed X-Road release.

- [ ] Establish the approved Central Server and certification/trust-anchor configuration for the standalone instance.
- [ ] Configure the approved member classes before attempting to register identifiers that use them.
- [ ] Register the education provider member and its `EDUCATION` subsystem using the approved identifier from the project catalogue.
- [ ] Register the provider Security Server and associate the provider member/subsystem with SS4.
- [ ] Complete the Security Server authentication certificate and verify its validity and trust chain.
- [ ] Configure the SS4 internal TLS key/certificate lifecycle for the ingress mTLS client identity. Generate a CSR through the Security Server's supported key-management process; have the approved CA issue the appropriate certificate; import it through the supported Security Server workflow. Do not export or copy the private key out of SS4.
- [ ] Install the corresponding trusted CA certificate in the ingress trust bundle at `secrets/education-xroad-ingress/security-server-client-ca.pem`.
- [ ] Configure the ingress server certificate and private key. Verify its SAN against the provider service URL and verify the certificate chain.
- [ ] Configure the provider information-system URL in SS4 to use HTTPS and enable certificate verification. Add the ingress server certificate to SS4's information-system TLS certificate trust list using the supported interface.
- [ ] Confirm the TLS handshake succeeds in both directions required by the selected topology. Record certificate fingerprints, issuer, validity, and renewal owner—never private key material.

Do not infer exact UI labels or API endpoints from this runbook; use the official guide matching the installed X-Road release.

## 5. Stage 3 — publish the service and restrict consumers

- [ ] Publish the service description corresponding to `xroad/contracts/education-credential-verification.openapi.json` through the provider Security Server.
- [ ] Confirm the published service identifier matches the proposed provider member, subsystem, service code, and version in `xroad/policies/education-provider-access.json`.
- [ ] Confirm the only exposed operation is `getPublicEducationCredentialVerification` and the single-record GET route.
- [ ] Configure the Security Server service ACL to the exact approved consumer member/subsystem identifiers. Do not use wildcard or broad member access.
- [ ] Confirm the application policy independently allow-lists the same consumers and exact operation.
- [ ] Confirm each request must carry the exact declared purpose and one-record scope; deny missing, altered, or unapproved values.
- [ ] Verify direct API access is impossible from the X-Road network and from the host. The API must only accept trusted ingress context.
- [ ] Verify no list, search, bulk export, arbitrary URL fetch, or direct database operation is exposed.
- [ ] Verify responses contain only the reviewed fields and are explicitly classified `SYNTHETIC`.

A Security Server ACL is not a replacement for provider application authorization. Both controls must agree.

## 6. Stage 4 — acceptance test matrix

Use only seeded synthetic credential identifiers. Capture test evidence with timestamps, build identifiers, certificate fingerprints, and correlation IDs; redact secrets and personal data.

| Test | Expected result |
| --- | --- |
| Valid SS4 client certificate, registered consumer, allowed service, approved purpose, existing synthetic credential | Request reaches provider and returns the documented synthetic verification response. |
| No client certificate | TLS connection rejected by ingress. |
| Client certificate from an untrusted CA | TLS connection rejected by ingress. |
| Expired or revoked client certificate | Connection rejected according to the configured certificate validation and revocation policy. |
| Missing or incorrect proxy-to-app token | Provider does not construct trusted caller context; request fails closed. |
| Direct request to API from an untrusted network | No network path; if reached in an isolated test, request fails closed. |
| Consumer not on the provider allow-list | Application denies request and records a denial audit event. |
| Wrong service identifier or operation | Application denies request. |
| Missing or unapproved purpose | Application denies request. |
| Bulk/list route or multi-record scope | No such operation is published; request is rejected. |
| Unknown synthetic credential | Documented not-found response; no unrelated record is disclosed. |
| Response schema inspection | No undeclared fields, CNIC, secrets, or non-synthetic classification. |
| Audit inspection | Allow and deny events include client/service, purpose, correlation ID, resource reference, decision, and timestamp without logging secrets. |
| Container/network inspection | API remains private; only the ingress can reach it; SS4 cannot address the API directly. |

**Acceptance evidence:** attach the test report to the deployment record. A green unit test or successful TLS handshake alone is not end-to-end X-Road acceptance.

## 7. Stage 5 — operational readiness

- [ ] Monitoring covers Security Server health, service availability, certificate expiry, failed authentication, authorization denials, and audit pipeline health.
- [ ] Alerts are routed to accountable operators and tested.
- [ ] Audit storage has access controls, integrity protection, retention limits, and a documented review process.
- [ ] Secrets and private keys have documented custody, rotation, backup, and revocation procedures.
- [ ] Security Server, Central Server, database, configuration, and archive backups are encrypted and restoration-tested.
- [ ] Incident playbooks cover compromised keys, untrusted consumer, accidental disclosure, service outage, and trust-anchor compromise.
- [ ] Rate limits, timeouts, request-size limits, availability objectives, and recovery objectives are tested.
- [ ] Change management covers contract versioning, consumer re-approval, ACL changes, and backward compatibility.
- [ ] A production-readiness review is signed by the trust-domain authority, service owner, security operator, and legal/privacy authority.

## 8. Decommissioning and rollback

1. Revoke consumer access and service ACLs before removing provider service publication.
2. Disable or unregister the service/member according to the trust-domain authority's procedure.
3. Revoke compromised or retired certificates and remove obsolete trust entries.
4. Preserve required audit evidence under the approved retention policy.
5. Remove local secrets and destroy test volumes only after required evidence is retained.
6. Record the reason, approvals, effective time, and verification of decommissioning.

## 9. Official technical references

Use the documentation version matching the deployed release:

- [X-Road Security Server User Guide](https://docs.x-road.global/Manuals/ug-ss_x-road_6_security_server_user_guide.html)
- [X-Road REST Message Protocol](https://docs.x-road.global/Protocols/pr-rest_x-road_message_protocol_for_rest.html)
- [X-Road Security Server Sidecar Security Guide](https://docs.x-road.global/Sidecar/security_server_sidecar_security_guide.html)

## Current repository status

The repository contains a proposed member catalogue, draft service contract and access policy, application authorization, an optional SS4/mTLS ingress Compose topology, and offline validation. It does **not** contain provisioned trust anchors, registered members, issued certificates, a published provider service, configured consumer ACLs, or a successful end-to-end X-Road transaction. All current application records and examples remain synthetic.
