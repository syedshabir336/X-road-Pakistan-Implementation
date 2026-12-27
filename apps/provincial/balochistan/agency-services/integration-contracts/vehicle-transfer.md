# Excise / Motor Registration Authority contract proposal

**Provider:** Balochistan Excise, Taxation and Anti-Narcotics Department / designated Motor Registration Authority. **Biometric provider:** NADRA or another authority-approved service, under a separate agreement.

## Proposed operations
1. `lookup_vehicle`: verify registration/chassis references and return the minimum permitted vehicle attributes.
2. `check_transfer_eligibility`: check tax arrears, theft/hold flags, liens and required documents.
3. `verify_party_biometric`: consume an authenticated provider-signed verification result for the seller or purchaser; do not receive or store biometric templates.
4. `submit_transfer`: submit an eligible transfer package after both required parties are verified.
5. `get_transfer_status`: return authoritative approval, fee, registration certificate and dispatch status.

## Required agency decisions
- Approved biometric channel, transaction consent text, freshness window, retry and exception path.
- Vehicle identity, ownership, tax, arrears, theft, lien and inter-provincial checks.
- Fees, payment provider, inspection requirements and certificate issuance.
- Authorised exceptions for death, company ownership, power of attorney, unavailable party or court order.
- Retention, dispute resolution, correction, audit and public verification fields.

**Authority rule:** the portal cannot declare biometrics complete. Only an authenticated provider assertion accepted by Excise may satisfy identity verification. Only the Motor Registration Authority's signed response changes the official ownership record.
