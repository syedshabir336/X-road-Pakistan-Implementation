# Balochistan Digital Stamp, Affidavit & Notary Services

Standalone sandbox-first pilot for the Government of Balochistan workflow. This is **not an official government service**, does not issue legally valid e-stamps or notarized instruments, and must not receive real citizen data until the competent authorities approve the legal, security, privacy and treasury integrations.

## First pilot scope

- Citizen-facing application for stamp paper, affidavit preparation and notarization appointment requests.
- Application references, lifecycle tracking and append-only workflow audit events.
- Province/district capture and configurable instrument codes.
- Fee schedules are empty by default. No stamp duty rates are guessed or embedded. An authorized provincial treasury / Board of Revenue notification must be loaded with its effective dates, instrument mapping, authority reference and approval before quoting a fee. Effective-date checks use the Pakistan civil date (`Asia/Karachi`), and impossible calendar dates are rejected.
- Treasury payment is deliberately unavailable until an approved payment provider and treasury reconciliation contract are implemented. An application cannot be marked paid by a browser action. The signed treasury webhook verifies an HMAC callback, currency and exact assessed amount, rejects receipt/payment-reference reuse across applications, and accepts only an exact repeat callback as idempotent.
- Officers can retrieve a bounded application event history through a protected audit endpoint. New events use a per-application SHA-256 hash chain; the endpoint verifies the full chain before returning a page and flags older unsealed events. This detects accidental or partial record alteration, but is not a tamper-proof ledger against a database administrator who can rewrite the whole chain. Production should anchor signed chain heads in independently controlled immutable storage. Officer approval and document issuance are disabled until a secret is configured. Issuance requires approval and a treasury receipt. Notarization is never auto-issued: a licensed notary must verify identity, witness execution and make the legally required register/seal entry.
- Appointment requests require a valid ISO 8601 date/time with an explicit UTC offset and reject past times. The portal explicitly separates an appointment from legal notarization. Remote notarization and electronic signatures must not be enabled until the applicable Balochistan law, rules and government policy expressly permit them.

## Run locally

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
python -m pytest -q
```

The test suite creates a fresh temporary SQLite database for each test and does not use or clear the default local sandbox database.

Open http://127.0.0.1:8000 for the portal and /docs for the API. The officer-only event history is available at `GET /api/v1/balochistan/stamp-services/applications/{reference}/audit` with the `X-Officer-Key` header.

## Configuration

- `BALOCHISTAN_STAMP_DATABASE_URL`: isolated database (defaults to local SQLite).
- `BALOCHISTAN_TREASURY_WEBHOOK_SECRET`: secret shared only with the authenticated treasury callback integration; unset means callback disabled.
- `BALOCHISTAN_STAMP_OFFICER_API_KEY`: provincial officer API credential; unset means review and issuance disabled.

Never expose the officer key or webhook secret to a browser. Production requires managed secrets, TLS, role-based officer identity, MFA, secure document storage, retention controls, rate limits, CSRF/CORS policy, monitoring, backups, independent security testing, signed treasury integration and independently anchored audit-chain checkpoints.

## Workflow and legal boundary

1. Applicant prepares a draft and creates an application.
2. Applicant submits; system quotes a fee only when a current approved provincial schedule exists.
3. Applicant pays through a future official treasury channel; only a verified treasury receipt can mark the application paid.
4. A provincial officer reviews the request. An approved stamp instrument can be issued only after verified payment.
5. Affidavit/notary users can request an appointment. The notary completes identity checks, witnessing, register entry and seal under the applicable law. The application tracker is not a substitute for those legal acts.

Before production, the Government must identify the competent Board of Revenue / Stamp authority, Treasury, notified stamp schedule and amendments, approved payment channels, authorized stamp vendors/officers, applicable Stamp Act and provincial amendments/rules, Notaries Act/rules, admissible electronic signatures, identity proofing, document retention, dispute/refund/appeal procedures, and the legal effect of electronic instruments. Do not presume a generic e-signature makes an affidavit or notarization valid.

All current records created by the local app are demonstration data. Do not enter CNIC, bank details, signatures, or real affidavits.
