# Agency-local police-record exchange service

Synthetic-only first implementation of the versioned police disclosure contract in the repository. Each agency runs a separate instance and database. The default agency is FIA; set `POLICE_EXCHANGE_AGENCY` to one of `FIA`, `NCCIA`, `ISLAMABAD_POLICE`, or `BALOCHISTAN_POLICE`.

## Local development

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
POLICE_EXCHANGE_ALLOW_SYNTHETIC_DEMO=true POLICE_EXCHANGE_XROAD_CLIENT_AGENCY_MAP='{"NCCIA-CLIENT":"NCCIA","FIA-LOCAL":"FIA"}' uvicorn app.main:app --reload
pytest -q
```

The synthetic demo mode accepts only the fixed demo actor names in tests and must never be enabled on a shared, staging, internet-facing, or production deployment. Use fictional references only.

## Source-agency review dashboard

Run the service and open `/review` through the trusted agency X-Road gateway. A source-agency disclosure officer can load the pending queue, select the exact fields to disclose, enter a reason, and approve, partially approve, or deny. The dashboard uses the authenticated OIDC token for API calls; the gateway must inject the trusted `X-Road-Client` and `X-Road-Purpose` headers. It is a minimal operational UI, not a substitute for agency identity governance or a security review.

## Security boundary

- Production requests fail closed unless an OIDC issuer, RS256 JWKS endpoint, audience, and trusted X-Road client-to-agency map is configured.
- The X-Road client identifiers are explicitly mapped to agency identities. X-Road headers must be inserted/verified by a trusted Security Server ingress that strips client-supplied copies. Direct internet exposure of this API is not supported.
- The production OIDC integration still requires authority-backed officer appointment and role claims, active-session/revocation checks, MFA policy, and operational identity lifecycle. A JWT signature alone does not establish legal authority.
- Source agency decisions are checked against the authenticated source officer identity and agency role. The requesting officer cannot decide their own request.
- Requests are scoped to one exact FIR reference. There is no person-wide search, fuzzy matching, bulk export, or universal person identifier.
- Only approved requested fields from the explicit disclosure allow-list are returned. Party references and roles are withheld in this increment.
- Audit events are digest chained. This is tamper-evident application logging, not independently immutable storage; production needs separately administered WORM retention and integrity monitoring.
- FIRs and allegations are not proof of guilt. No automated adverse decision is implemented.

## Contract and limitations

Routes implement the first three operations in `xroad/contracts/police-record-exchange.openapi.json`. This increment uses agency-local SQLite for synthetic testing only. Production database adapters, agency-specific record ingestion, authority-managed officer provisioning, legal review, retention/correction workflows, independent audit storage, and X-Road deployment/ACL configuration remain required. No government agency connection or approval is claimed.
