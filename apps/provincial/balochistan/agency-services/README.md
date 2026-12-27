# Balochistan agency services (independent sandboxes)

Four separately deployable FastAPI applications, each with its own SQLite database, API, portal landing page, staff credential and audit table:

| Service | Responsible authority | Sandbox capability |
|---|---|---|
| `court-efiling` | High Court of Balochistan / competent district judiciary | Filing intake, submission, registry scrutiny placeholder, status and event history |
| `bar-council` | Balochistan Bar Council | Enrolment applications, council decision placeholder, sandbox directory and verification |
| `land-transfer` | Board of Revenue / Revenue Department and competent registration officers | Parcel/deed reference intake, consent evidence references and revenue review placeholder |
| `vehicle-transfer` | Excise, Taxation and Anti-Narcotics Department / Motor Registration Authority | Platform-owned vehicle registry, controlled migration import, seller/buyer evidence, Excise review, atomic ownership update and ownership history |

## Isolation and run

Each service is independent. From its own directory:

```sh
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
AGENCY_TOKEN='replace-with-a-long-random-secret' uvicorn app.main:app --reload
```

Set a distinct `DB_PATH` per deployment. Staff actions fail closed unless a separate `AGENCY_TOKEN` is configured. See each service README for details.

## Authority boundary

This is a citizen-led proof of concept, not an official government portal. It uses no live agency APIs, registry databases, court CMS, biometric service or real identity data. All party, parcel, deed, case and vehicle references must be synthetic. The services do not issue legal filings, advocate licences or land title/mutations. The vehicle service maintains ownership records in the replacement-platform registry; it is not legally authoritative until formal Excise/MRA approval and cutover.

No cross-agency shared database or shared staff identity is introduced. Any future X-Road integration must use separately approved provider/consumer contracts, agency-controlled credentials, data minimisation, purpose limitation, security review and written authorisation from each competent authority. Production use is NO-GO until those approvals and legal/security gates are evidenced.

## Citizen portals

Each service now has a small responsive HTML citizen-facing pilot form at `/`, with a reference-status lookup and link to `/docs`. These pages explicitly warn against real personal data and distinguish sandbox receipts from legal/official outcomes. Public reference lookups return only reference, status and timestamps; they no longer return submitted application payloads.

## Proposed agency integration contracts

See [integration contract proposals](integration-contracts/README.md) and the four separate judiciary, Bar Council, Board of Revenue and Excise contract files. These are negotiation templates only. No agency endpoint, live credential or biometric provider has been configured. An agency-signed response—not a transport acknowledgement—must determine authoritative status.

## Vehicle registry replacement

The vehicle service is more advanced than the other pilots: it has a platform-owned registry and a complete internal ownership-transfer lifecycle. Controlled migration/import creates the initial vehicle records; transfer applications validate the current owner, chassis, tax and hold state; provider-authenticated evidence is required for both parties; authorised Excise staff approve or reject; and approval atomically updates the platform owner and ownership history. See the vehicle service README and the vehicle cutover contract for the production gates. The current HMAC biometric adapter and shared-token staff auth are development seams, not production-grade security.
## Versioned agency contract files

In addition to the negotiation notes in `integration-contracts/`, each standalone service now carries a machine-readable `integration-contract.yaml`. Every file is explicitly marked `PROPOSED_ONLY`; the schemas are design artefacts and do not enable an adapter or imply agency approval.

- [Court e-filing](../court-efiling/integration-contract.yaml)
- [Bar Council](../bar-council/integration-contract.yaml)
- [Land registration and mutation](../land-transfer/integration-contract.yaml)
- [Excise vehicle transfer](../vehicle-transfer/integration-contract.yaml)

The portal pages and the underlying independent APIs were already included in the merged service baseline. This follow-up adds the versioned agency contracts and their automated presence/security checks without replacing newer service implementations from `main`.
