# Agency integration contracts — proposal templates

These are proposed interface contracts for negotiation with each competent authority. They are not approved government API specifications and contain no production URLs, credentials or assumptions of access. No network adapter is enabled in this pilot.

## Non-negotiable integration profile

- Separate provider/consumer agreement, service owner, data controller, purpose, legal basis, retention schedule and support SLA for each agency.
- Agency-owned X-Road security server or another agency-approved gateway; mutually authenticated transport, message signing, least-privilege client permissions and certificate lifecycle.
- No shared cross-agency database, credentials, identity namespace or broad "super-admin".
- Use opaque application references, idempotency keys, correlation IDs, UTC timestamps and versioned schemas. Do not send raw identity numbers or documents unless the agency's approved schema and legal basis explicitly require them.
- Provider is authoritative. A successful transport response is not a legal decision; only the agency's signed business response is authoritative.
- Every write is auditable, attributable to an agency officer/service identity, replay-protected and reconciled. Timeouts must be retried idempotently, not duplicated.
- Sandbox data must never be promoted into a live register. Use distinct endpoints, keys, certificates and datasets for test and production.

## Common proposed request envelope

```json
{
  "contract_version": "1.0",
  "correlation_id": "uuid",
  "idempotency_key": "opaque-unique-key",
  "submitted_at": "UTC RFC3339 timestamp",
  "request_reference": "opaque-pilot-reference",
  "payload": {}
}
```

## Common proposed response envelope

```json
{
  "contract_version": "1.0",
  "correlation_id": "same-uuid",
  "agency_transaction_reference": "agency-issued-reference",
  "decision": "RECEIVED|PENDING|ACCEPTED|REJECTED|NEEDS_INFORMATION",
  "decision_at": "UTC RFC3339 timestamp",
  "reason_code": "agency-defined-code",
  "message": "agency-defined explanation",
  "signature": "detached agency signature or gateway-provided integrity proof"
}
```

The envelope is a design proposal only. Each authority must approve its own field names, signature profile, error model and status vocabulary. Do not infer a legal status from generic HTTP 200.

## Separate contract files

- `court-efiling.md` — judiciary filing and registry contract.
- `bar-council.md` — advocate roll/enrolment verification contract.
- `land-transfer.md` — deed registration, revenue mutation and land-record contract.
- `vehicle-transfer.md` — Excise transfer and biometric attestation contract.

## Go-live gate

No adapter may be enabled until the authority has signed the contract, supplied an approved test environment and credentials, accepted security/privacy impact assessments, and signed off conformance tests. This repository intentionally has no live agency endpoint configuration.
