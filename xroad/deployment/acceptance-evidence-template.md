# X-Road education provider — acceptance evidence record

**Purpose:** capture reproducible evidence for the staged SS4 onboarding runbook.  
**Environment:** standalone development trust domain; synthetic data only.  
**Status:** template only. No test is represented as executed by this file.

> Do not attach private keys, keystores, passwords, PINs, bearer tokens, unredacted personal data, or secret-bearing command output. Store evidence in the approved restricted evidence repository and link to it here.

## 1. Change and environment record

| Field | Value |
| --- | --- |
| Evidence record ID | `[record-id]` |
| Environment / trust-domain name | `[name; confirm standalone]` |
| Deployment change / ticket | `[reference]` |
| Repository commit | `[full SHA]` |
| X-Road release and image digests | `[versions and immutable digests]` |
| SS4 member / subsystem identifier | `[approved identifier]` |
| Provider service identifier | `[service identifier and version]` |
| Test operator | `[name / role]` |
| Independent reviewer | `[name / role]` |
| Execution window (UTC) | `[start — end]` |

## 2. Certificate and trust inventory

Record public certificate metadata only. Never record private key material.

| Purpose | Subject / SAN | Issuer | SHA-256 fingerprint | Validity | Revocation check | Owner |
| --- | --- | --- | --- | --- | --- | --- |
| Ingress server TLS | | | | | | |
| SS4 client mTLS | | | | | | |
| Trust anchor / issuing CA | | | | | | |

- [ ] Ingress certificate SAN matches the exact HTTPS service hostname.
- [ ] SS4 client certificate chains to the specifically approved client-auth CA.
- [ ] Key usages / extended key usages are appropriate for each role.
- [ ] Certificate validity and revocation status were checked at execution time.
- [ ] Renewal, revocation, and compromise contacts are recorded.

## 3. Topology and configuration evidence

| Check | Evidence reference | Result | Reviewer |
| --- | --- | --- | --- |
| API has no published host port | | Pending | |
| Ingress has no unintended published host port | | Pending | |
| SS4 management interfaces are loopback-bound | | Pending | |
| API is attached only to the private provider backend network | | Pending | |
| SS4 cannot directly address the provider API | | Pending | |
| Ingress is the only intended bridge between SS4 and API | | Pending | |
| Ingress rejects untrusted client certificates | | Pending | |
| Proxy-to-app shared secret is high entropy and held outside source control | | Pending | |
| Logs and diagnostics redact credentials and sensitive payloads | | Pending | |

Attach sanitized outputs from `docker compose ps`, `docker network inspect`, and relevant container network inspection. Redact environment variables and mount contents before attaching output.

## 4. Synthetic end-to-end acceptance matrix

Use only seeded synthetic identifiers. Record one execution per test; do not mark a test passed based solely on a unit test, direct API call, or TLS handshake.

| ID | Scenario | Expected outcome | Actual outcome / HTTP or TLS result | Correlation ID | Evidence reference | Status |
| --- | --- | --- | --- | --- | --- | --- |
| AT-01 | Registered consumer, valid SS4 certificate, allowed service and purpose, existing synthetic credential | Documented synthetic verification response | | | | Not run |
| AT-02 | No client certificate | TLS handshake rejected | | | | Not run |
| AT-03 | Client certificate issued by untrusted CA | TLS handshake rejected | | | | Not run |
| AT-04 | Expired or revoked client certificate | Rejected under configured validation policy | | | | Not run |
| AT-05 | Missing or incorrect proxy-to-app token | Fail closed; no trusted caller context | | | | Not run |
| AT-06 | Direct API request from untrusted network | No network path; if isolated reachability test is possible, fail closed | | | | Not run |
| AT-07 | Consumer absent from provider allow-list | Authorization denied and audited | | | | Not run |
| AT-08 | Wrong service identifier or operation | Authorization denied | | | | Not run |
| AT-09 | Missing or unapproved purpose | Authorization denied | | | | Not run |
| AT-10 | List, bulk, or multi-record request | No such operation; request rejected | | | | Not run |
| AT-11 | Unknown synthetic credential | Documented not-found response; no unrelated data | | | | Not run |
| AT-12 | Response schema inspection | Only declared fields; synthetic classification; no CNIC or secrets | | | | Not run |
| AT-13 | Audit inspection | Allow and deny events contain required metadata without secrets | | | | Not run |
| AT-14 | Container and network inspection | API remains private; ingress-only application path | | | | Not run |

**Status vocabulary:** `Not run`, `Passed`, `Failed`, `Blocked`, `Not applicable`. A blocked test requires a reason and an owner; it is not a pass.

## 5. Defect and exception log

| ID | Finding / failed assertion | Severity | Owner | Remediation ticket | Retest evidence | State |
| --- | --- | --- | --- | --- | --- | --- |
| | | | | | | |

Any exception must have a documented risk owner, scope, expiry, compensating control, and approval. Do not waive certificate validation, consumer authorization, or private-network isolation to obtain a green test.

## 6. Operational readiness evidence

| Control | Evidence reference | Result | Owner |
| --- | --- | --- | --- |
| Certificate-expiry monitoring and alert test | | Pending | |
| Authentication and authorization-denial alert test | | Pending | |
| Audit integrity, access control, and retention | | Pending | |
| Encrypted backup and restoration test | | Pending | |
| Key compromise and revocation exercise | | Pending | |
| Incident escalation and contact test | | Pending | |
| Recovery objectives and service limits | | Pending | |

## 7. Sign-off and release gate

- [ ] All mandatory acceptance tests passed, or formally approved exceptions are documented.
- [ ] Failed and blocked tests have owners and tracked remediation.
- [ ] Independent reviewer verified the evidence and configuration.
- [ ] Security, privacy, legal, and trust-domain approvals are recorded.
- [ ] No real personal data was used in this development acceptance exercise.
- [ ] Production readiness has been assessed separately; this development evidence is not production authorization.

| Approver role | Name | Decision | Date (UTC) | Approval reference |
| --- | --- | --- | --- | --- |
| Trust-domain authority | | | | |
| Provider service owner | | | | |
| Security operator | | | | |
| Privacy / legal authority | | | | |
| Independent reviewer | | | | |

## 8. Evidence index

List immutable, access-controlled evidence locations and hashes. Keep the evidence itself outside Git unless it is sanitized, non-sensitive, and approved for publication.

| Artifact | Restricted location | SHA-256 | Captured (UTC) | Notes |
| --- | --- | --- | --- | --- |
| Sanitized topology inspection | | | | |
| Public certificate metadata | | | | |
| SS4 service / ACL configuration export | | | | |
| Synthetic request and response traces | | | | |
| Audit samples | | | | |
| Test execution report | | | | |
