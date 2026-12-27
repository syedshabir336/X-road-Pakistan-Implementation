# Balochistan land transfer sandbox

Agency owner: Board of Revenue Balochistan / Revenue Department and the competent registration and revenue officers. The Board maintains land ownership records and supervises mutation. The province is digitising land records; this prototype does not connect to LRMIS/LIMS or a live land registry.

Features: synthetic parcel/deed references, transfer intake, consent-evidence reference capture, revenue review placeholder and audit events. No official title, mutation, deed or ownership status is created or modified. Consent evidence references are not treated as verified signatures.

Run: `pip install -r requirements.txt && uvicorn app.main:app --reload`. Set isolated `DB_PATH` and strong `AGENCY_TOKEN`; officer endpoints fail closed without it.

Before live use: obtain Board of Revenue and registration authority approval; map Registration Act, 1908 and Balochistan Land Revenue Act/rules; integrate authoritative deed registration, parcel maps, encumbrances, court stays, inheritance/succession, tax/fee assessment, biometrics/e-signatures, mutation attestation, appeals, audit and citizen dispute mechanisms. No approval endpoint can alter title in this prototype.


## Citizen portal and proposed integration

The responsive pilot portal is served at `/`; it supports synthetic transfer intake and privacy-minimised status lookup. It does not change title or mutate the land register. See [`integration-contract.yaml`](integration-contract.yaml) for a proposed Board of Revenue/registrar interface only. No land system is connected.
