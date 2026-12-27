# Board of Revenue / land registration contract proposal

**Providers:** Board of Revenue Balochistan and the competent deed-registration authority, each within its statutory mandate. **Consumer:** separate land-transfer workflow.

## Proposed operations
1. `resolve_parcel`: confirm parcel identity and permitted non-sensitive attributes.
2. `check_encumbrances`: return approved restrictions, court stays, liens or competing claims.
3. `validate_registered_deed`: verify deed registration and registrar reference.
4. `submit_mutation_case`: submit a mutation request to the competent revenue officer.
5. `get_mutation_status`: return authoritative scrutiny, hearing, attestation, appeal and record-update states.

## Required agency decisions
- Division of authority between deed registration, revenue mutation and final land-record maintenance.
- Parcel/khata/khasra identifiers, boundary and map versioning, ownership share and inheritance models.
- Identity, authority/POA, seller/buyer consent, biometric/e-signature and witness verification.
- Tax/fee assessment, court stays, mortgages/encumbrances, succession and dispute flags.
- Public extract policy, correction process, objections, appeals and audit/retention.

**Authority rule:** a registered deed and a revenue mutation are distinct legal steps. Neither portal intake nor a deed reference by itself changes the authoritative record of title. Do not infer ownership from an unverified response.
