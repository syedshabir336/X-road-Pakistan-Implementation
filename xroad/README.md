# Project-owned X-Road service contracts

This directory is the source of truth for the proposed Pakistan X-Road member catalogue, service contracts, and access policies. It describes a future, standalone trust domain. It does not register members, configure a Security Server, create certificates, or establish legal authority.

## Contents

- `registry/members.json`: proposed member classes, member identifiers, and subsystem names.
- `contracts/education-credential-verification.openapi.json`: proposed REST provider contract for synthetic credential verification.\n- `contracts/foreign-national-registry.openapi.json`: proposed REST contract for the synthetic passport, visa, border movement and provincial registration provider.
- `policies/education-provider-access.json`: deny-by-default education consumer policy.\n- `policies/foreign-national-registry-access.json`: least-privilege NHI consumer policy for passport, visa and provincial status only.
- `../scripts/validate_xroad_contracts.py`: offline consistency checks used by CI.
- `../scripts/preflight_xroad_education.sh`: local fail-closed preflight for the optional education SS4/mTLS profile; checks operator-provisioned inputs but does not perform X-Road registration or connectivity tests.
- `deployment/education-provider-onboarding.md`: staged operator checklist for education provider onboarding.\n- `deployment/foreign-national-xroad-onboarding.md`: SS2/SS3 onboarding plan for the synthetic foreign-national registry.
- `deployment/acceptance-evidence-template.md`: reusable record for certificate metadata, topology checks, the 14-case end-to-end matrix, defects, and sign-off.

## X-Road identifier structure

A client identifier is composed from the X-Road instance, member class, member code, and optional subsystem code. This project proposes `PAKISTAN-FUTURE` as its instance name and `GOV`, `PROV`, and `EDU` as member classes. Member-class codes must be configured in the future Central Server before these identifiers can be registered. The catalogue entries are placeholders only.

## Trust and authorization

X-Road authenticates and protects member-to-member transport; it does not by itself prove a citizen's identity or grant a consumer legal permission to access a record. Each provider must independently enforce:

1. X-Road client identity and service-level ACL.
2. Local consumer allow-list and operation-level permission.
3. Purpose limitation and record-level scope.
4. Rate limits, replay/idempotency policy where applicable, and bounded response sizes.
5. Auditing of member/client identity, service, purpose, correlation ID, resource reference, decision, and timestamp.
6. Data minimisation; no CNIC or unnecessary personal information in cross-domain payloads.

A Security Server header must never be trusted merely because a caller supplied it over a direct network connection. The provider must be reachable only through its intended Security Server path, and any trusted proxy identity must be cryptographically or network-bound to that path. Do not expose a direct bypass route.

## Provider-side enforcement status

The foreign-national provider now has a dedicated SS3 profile, isolated backend network, mTLS ingress and application-side ingress-token plus X-Road caller allow-list checks. The NHI service calls it only through the SS2 consumer proxy. Its datasets are fictional and provider-owned; no external government systems are queried. Member registration, service publication, certificates, ACLs and a live end-to-end call remain operator steps.\n\nThe education provider now has application-side authorization primitives in `apps/federal/education-registry/app/xroad_access.py`, wired to the one-record public-verification endpoint. It fails closed unless a trusted ingress adapter injects an `XRoadCallerContext`; the HTTP `X-Road-Client` header is not an authentication source. The endpoint checks the local consumer allow-list, service ID, operation, exact declared purpose, and one-record resource shape, and persists allow/deny audit events.

**Development ingress topology added:** the optional `xroad-education-ingress` Compose profile defines a dedicated education Security Server (SS4), a mutual-TLS Nginx ingress, and an internal-only application network. SS4 can reach the ingress on the X-Road network; the education API is reachable only from the ingress on a separate internal backend network and has no published host port. Nginx validates the SS4 client certificate against a dedicated operator-provisioned CA and overwrites a private proxy-to-app token. The application verifies that token before constructing its trusted X-Road caller context.

**Not yet operational:** no certificates, trust anchor, SS4 registration, service ACL, service description, or end-to-end Security Server-to-provider test are committed or provisioned. The ingress profile refuses to start without the local certificate files and high-entropy token. The endpoint therefore remains fail-closed until an operator completes those steps. This design does not claim production trust-domain readiness.

## Activation gates

Before any real X-Road member is onboarded: approve the national trust-domain governance, configure member classes and identifiers, establish CA/trust-anchor and certificate lifecycle, register members/subsystems, publish service descriptions, configure consumer ACLs, conduct threat/privacy/security reviews, and test audit/incident/recovery controls. All real data exchange requires a documented legal basis and data-sharing agreement.

All contracts and examples in this repository are synthetic and non-production.
