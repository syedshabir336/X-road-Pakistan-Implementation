# Excise / Motor Registration Authority integration and cutover contract

**System of record target:** the Balochistan replacement platform's vehicle registry. The new platform owns its vehicle record, transfer workflow and ownership history. Legacy Excise data is imported through a controlled, reconciled migration; the legacy system is not called for every new transfer after the formally approved cutover.

**Authority and approvals:** the Excise, Taxation and Anti-Narcotics Department / designated Motor Registration Authority must approve the replacement registry, data fields, migration baseline, operating procedures, biometric channel, fees, exceptions, audit and legal cutover. This file is a proposed contract, not evidence that those approvals have been granted.

## Replacement-platform capabilities

- Controlled initial registration and migration import with unique registration/chassis identifiers.
- Current-owner validation, active-record checks, tax status and legal/administrative holds.
- Transfer application, two-party identity-evidence references, officer review and explicit terminal decisions.
- Transactional ownership update and immutable-by-application ownership history.
- Public status disclosure minimised to opaque reference, state and timestamps.

## Required production integrations and controls

1. **Identity / biometric provider:** seller and buyer assertions separately identify the transaction, party, provider event, outcome and verification time. Assertions must be provider-authenticated, fresh, replay-protected and verifiable using the agreed public-key trust chain. No biometric templates or raw biometric images enter the platform.
2. **Revenue and vehicle eligibility:** approved rules for tax dues, arrears, theft flags, liens, court holds, inspection, vehicle identity and inter-provincial status. Define source-of-truth ownership of each flag and its freshness.
3. **Fees and payments:** approved fee schedule, assessment versioning, payment gateway callbacks, reconciliation, refunds and failed/duplicate payment handling. Do not mark a transfer complete based on a browser redirect or payment initiation.
4. **Exceptions:** death/estate, corporate ownership, power of attorney, court orders, disputed ownership, unavailable parties, correction of legacy data and manual biometric exceptions require explicit legal rules and dual-control approval.
5. **Certificates and verification:** define digital registration certificate issuance, revocation/reissue, public verification fields, delivery and offline fallback.
6. **Migration and cutover:** signed source extracts, record counts and control totals, duplicate/conflict queue, sampled document verification, owner/chassis reconciliation, rollback plan, freeze window, parallel-run criteria and formal cutover authority.
7. **Operations:** role-based access, MFA, segregation of duties, key/certificate lifecycle, monitoring, incident response, backups, disaster recovery, retention, privacy notices, dispute/appeal process and independent security assessment.

## Cutover rule

Before cutover, the legacy system remains the legally recognised record and migration discrepancies must be resolved through an authorised process. At the formally approved cutover, the replacement registry becomes the operational system of record under the Department's written designation. After cutover, a completed transfer updates the replacement registry transactionally; no legacy write-back is required unless the approved transition plan explicitly requires a synchronisation period. Never run two writable ownership masters.

The development HMAC adapter and shared-token staff authentication are not production trust mechanisms. Production requires approved provider signatures/mTLS, enterprise identity and RBAC/MFA, replay prevention, key rotation, hardened storage and external tamper-evident audit.
