# National police-record exchange — service implementation design

**Status:** synthetic implementation design; not an approved government service.  
**Baseline:** police exchange contract and access policy introduced in PR #168.  
**Implementation branch:** `feat/police-record-service-foundation`.

## 1. Service boundary

The police-record exchange is a federation of agency-owned services, not a national police database. FIA, NCCIA, Islamabad Police, and Balochistan Police remain authoritative for their own records. Each agency operates its own service instance, database, credentials, signing keys, retention schedule, and disclosure officers.

X-Road transports authenticated inter-agency requests. X-Road membership or transport authentication is not, by itself, a legal basis to disclose a record.

All fixtures and test data must be synthetic. No real CNIC, biometric, criminal-history, investigative, victim, witness, or informant data may be entered into the demonstrator.

## 2. Trust and request flow

1. The consumer service validates the X-Road client identity against an explicit allow-list.
2. The API validates an OIDC access token: signature, issuer, audience, expiry, active session, and required claims.
3. The officer identity must be human, individually attributable, enabled, and linked to an active appointment at the requesting agency.
4. The request must include an agency case reference, a permitted purpose, a legal-authority reference, the source agency, and an explicit set of record classes and fields.
5. The source agency resolves the exact FIR reference within its own records. No person-wide, fuzzy, biometric, CNIC-wide, or bulk search endpoint is provided.
6. The source agency's authorised disclosure officer reviews the request and records an approve, partial-approve, or deny decision with reasons.
7. The service returns only the approved fields. A partial decision is intersected with the requested fields and the policy allow-list; clients cannot expand it.
8. The source agency writes an audit event before disclosure. If the audit write fails, disclosure fails closed.
9. The consumer can retrieve request status using the opaque request identifier. Status responses reveal no protected record fields.

## 3. Core data model

The service database is agency-local and contains:

- `FirRecord`: opaque record ID, FIR reference, station code, registration date, record status, synthetic classification, and source agency.
- `CaseRecord`: opaque case ID, FIR relation, case reference, investigation status, and permitted case metadata.
- `DisclosureRequest`: requester agency/officer, case reference, source agency, purpose, legal-authority reference, requested record classes/fields, reason, lifecycle state, and timestamps.
- `DisclosureDecision`: source officer, decision, reason, approved fields, and decision timestamp. Decisions are immutable; corrections are new events.
- `AuditEvent`: actor, agency, action, request/record reference, field scope, decision, timestamp, correlation ID, and previous-event digest.

The model must not create a central person profile or a universal person identifier. Person references, where legally necessary, remain source-scoped opaque references and are not searchable across all agencies.

## 4. Lifecycle and state transitions

Allowed request transitions:

- `PENDING_SOURCE_REVIEW` → `APPROVED`
- `PENDING_SOURCE_REVIEW` → `PARTIALLY_APPROVED`
- `PENDING_SOURCE_REVIEW` → `DENIED`
- `PENDING_SOURCE_REVIEW` → `CANCELLED`
- `APPROVED` / `PARTIALLY_APPROVED` → `FULFILLED` only after an audited disclosure delivery
- Any terminal state is immutable; a new request is required for a changed scope.

Expired, revoked, unauthenticated, out-of-scope, or legally unverified requests are denied. No approval may be inferred from silence, timeout, or X-Road transport success.

## 5. Authorisation rules

- Default deny for every operation and every field.
- Requesting and source agencies must be distinct, recognised members with an explicitly configured service permission.
- Officer identity and active appointment are checked server-side; caller-supplied officer IDs are never accepted as proof of identity.
- The source agency's decision must be made by a distinct, authorised disclosure role.
- A decision may approve only a subset of fields requested and permitted by policy.
- High-risk record classes may require a second-person approval policy configured by the competent authority.
- Every denial must avoid confirming whether an unrelated person's record exists.
- No automated adverse action, risk score, guilt inference, or eligibility decision may be derived from an FIR or allegation.

## 6. API implementation sequence

Implement against the versioned OpenAPI contract already in `xroad/contracts/police-record-exchange.openapi.json`:

1. `POST /api/v1/police-records/firs/{fir_reference}/disclosure-requests`
2. `GET /api/v1/police-records/disclosure-requests/{request_id}`
3. `POST /api/v1/police-records/disclosure-requests/{request_id}/decision`

The first implementation must preserve the contract's closed schemas and reject unknown fields. Do not add a generic person search, list-all-FIRs, bulk export, or direct database endpoint.

## 7. Audit and operational safeguards

Audit events are append-only at the application layer and chained by digest. Production integrity additionally requires independently administered append-only/WORM retention, protected key management, clock synchronisation, monitoring, backup/restore testing, and periodic independent audit. A hash chain alone is not proof of immutability against a privileged database administrator.

Log metadata needed for accountability, but do not copy disclosed record contents, tokens, secrets, or unnecessary personal data into application logs. Audit access must itself be audited. Retention, correction, subject-access, legal hold, and breach-response rules require approval by each competent authority.

## 8. Release gates

This design is not production approval. Before any real agency deployment, each participating authority must approve its legal basis, permitted purposes, field catalogue, officer appointment source, disclosure roles, retention and correction rules, incident process, and inter-agency agreement. Security review must cover OIDC, X-Road ACLs, database isolation, audit integrity, key custody, threat modelling, penetration testing, and operational recovery.

The first code increment should run only with synthetic fixtures and explicit local-development configuration. Production mode must fail closed when identity, authority, audit, or source-agency decision dependencies are missing.
