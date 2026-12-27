# National Health Identity architecture

## Purpose

Provide a stable internal National Patient Identifier (NPI) for the national health exchange without creating a competing citizen or immigration master database.

## Pakistani authority and integration map

| Domain | Existing authority/system | Proposed integration responsibility |
|---|---|---|
| Citizen identity | NADRA (CNIC, NICOP, CRC, POC and identity verification) | Verify citizen identity assertions; do not copy the NADRA master record |
| Border entry/exit and traveller record | FIA Immigration Wing and IBMS Directorate | Verify permitted immigration/traveller assertions through an authorized interface |
| Visa issuance and policy | Ministry of Interior / Directorate General of Immigration & Passports; Pakistan Online Visa System | Obtain authoritative visa decision/status assertion through an approved interface |
| Provincial/local foreigner registration | Provincial Home Departments, police Special Branch and designated foreigner-registration units | Optional province-specific registration assertion, only where required by law and authorized |
| Health identity | National Health Identity service | Issue and manage opaque NPI; maintain minimal document fingerprints and provenance |
| Clinical records | Hospitals, laboratories, pharmacies and the health exchange | Keep clinical source-of-truth at providers; use NPI as a patient reference |

FIA describes IBMS as a national immigration system maintaining traveller arrival/departure data and supporting visa and foreigners-registration functions. FIA's 2025 annual report describes data-sharing/API links with Pakistan Online Visa System and the Foreigners Dashboard. This is evidence of an existing inter-agency integration ecosystem, not permission for this project to connect to it.

## Data and trust boundaries

1. NADRA and immigration authorities remain authoritative for their respective assertions.
2. NHI stores a random opaque NPI, identity-document fingerprints, limited display metadata, verification status, provenance and audit events.
3. Foreign passport identity verification and visa validity are independent assertions. An immigration status is not a clinical eligibility flag.
4. Hospital clinical records remain with the originating provider. The exchange indexes records and applies patient consent; it does not own hospital source records.
5. Identity proofing is not patient consent. A patient may be identified without granting any clinician access to records.
6. Temporary/emergency identities are valid clinical workflow references. Reconciliation with a verified identity requires a separately authorized, audited human process.

## Synthetic API implementation

See [health identity registry](../apps/federal/health-identity-registry/README.md). The current adapters are local deterministic test doubles only. A crosswalk can associate an NPI with a synthetic health-exchange patient key, but automatic NPI resolution in the exchange is not implemented yet.

## Legal and security gates before real integration

- Written authority, data-sharing agreement and approved purpose for each agency.
- Agency-issued API specifications, credentials, certificates and service-level agreements.
- Privacy impact assessment, retention schedule, access logging, breach response and independent security review.
- Data minimization, encryption at rest/in transit, HSM-backed key management, MFA and role/organization-bound authorization.
- Explicit governance for minors, guardians, refugees/asylum seekers, stateless persons, undocumented patients, deceased/unconscious patients and duplicate resolution.
- Emergency and urgent care must never be delayed because a document, visa or identity assertion is missing, expired or unavailable.

## Self-contained foreign-national authorities over X-Road

The foreign-national registry is an internal, synthetic provider rather than a live adapter to FIA, DGIP, NADRA or provincial police. It owns fictional passport, visa, border movement and provincial-registration assertions in its own database. The provider is exposed through SS3 with an mTLS ingress; NHI is the consumer through SS2. The proposed member identifiers and service contract are in `xroad/registry/members.json` and `xroad/contracts/foreign-national-registry.openapi.json`.

No external authority is called. This is a closed-loop software simulation, not an official immigration status or legal visa decision. X-Road member registration, trust-anchor/certificate setup, service publication, consumer ACLs and end-to-end verification still require operator configuration.
