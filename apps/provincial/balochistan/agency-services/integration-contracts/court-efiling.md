# Judiciary contract proposal

**Provider:** High Court of Balochistan / the competent district court registry, as designated by the judiciary. **Consumer:** separately authorised e-filing portal service.

## Proposed operations
1. `validate_filing`: registry checks jurisdiction, court, filing type, required document metadata and filing rules; returns validation findings only.
2. `lodge_filing`: submits a validated, signed filing package; only the court provider may issue the official institution/case reference.
3. `get_filing_status`: returns the authoritative registry status and event timestamps.
4. `get_fee_assessment` / `record_fee_payment`: only if the judiciary and treasury designate the provider and approved payment rails.

## Required agency decisions
- Court and case-type taxonomy, territorial jurisdiction and filing eligibility.
- Recognised e-signature, affidavit/oath and document admissibility rules.
- Filing time, after-hours receipt, limitation-period treatment, scrutiny/objection windows, resubmission and service rules.
- Court fee schedules and approved payment provider.
- Whether party/advocate identifiers may be verified against authoritative providers, and what minimum attributes are returned.
- Records retention, judicial confidentiality, sealed matters, public cause-list/status disclosure and correction/appeal procedure.

**Authority rule:** a portal acknowledgement is not filing. Only a signed registry acceptance response may be represented as an official court receipt. Never expose confidential pleadings through public status lookup.
