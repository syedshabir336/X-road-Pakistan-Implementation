# Balochistan Digital Stamp, Affidavit & Notary Services

Standalone sandbox-first pilot for the Government of Balochistan workflow. This is **not an official government service**, does not issue legally valid e-stamps or notarized instruments, and must not receive real citizen data until the competent authorities approve the legal, security, privacy and treasury integrations.

## First pilot scope

- Citizen-facing application for stamp paper, affidavit preparation and notarization appointment requests.
- Application references, lifecycle tracking and append-only workflow audit events.
- Province/district capture and configurable instrument codes.
- Fee schedules are empty by default. No stamp duty rates are guessed or embedded. An authorized provincial treasury / Board of Revenue notification must be loaded with its effective dates, instrument mapping, authority reference and approval before quoting a fee. Effective-date checks use the Pakistan civil date (`Asia/Karachi`), and impossible calendar dates are rejected.
- Treasury payment is deliberately unavailable until an approved payment provider and treasury reconciliation contract are implemented. An application cannot be marked paid by a browser action. The signed treasury webhook verifies an HMAC callback, currency and exact assessed amount, rejects receipt/payment-reference reuse across applications, and accepts only an exact repeat callback as idempotent.
- Officers can retrieve a bounded application event history through a protected audit endpoint. New events use a per-application SHA-256 hash chain; the endpoint verifies the full chain before returning a page and flags older unsealed events. This detects accidental or partial record alteration, but is not a tamper-proof ledger against a database administrator who can rewrite the whole chain. Production should anchor signed chain heads in independently controlled immutable storage. Officer review and document issuance require individually authenticated officer accounts with role permissions and (where applicable) district scope. Issuance requires approval and a treasury receipt. Notarization is never auto-issued: a licensed notary must verify identity, witness execution and make the legally required register/seal entry.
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

Open http://127.0.0.1:8000 for the portal and /docs for the API. The officer-only event history is available at `GET /api/v1/balochistan/stamp-services/applications/{reference}/audit` with an `Authorization: Bearer <token>` header.

## Configuration

- `BALOCHISTAN_STAMP_DATABASE_URL`: isolated database (defaults to local SQLite).
- `BALOCHISTAN_TREASURY_WEBHOOK_SECRET`: secret shared only with the authenticated treasury callback integration; unset means callback disabled.
- `BALOCHISTAN_OFFICER_BOOTSTRAP_SECRET`: one-time secret required to create the first provincial administrator through `POST /api/v1/balochistan/stamp-services/officers/bootstrap`. Configure it through a secret manager, perform bootstrap over TLS, then remove the secret from the runtime environment.
- `BALOCHISTAN_MFA_ENCRYPTION_KEY`: stable Fernet key used to encrypt authenticator secrets at rest. Generate one with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`; store it in the deployment secret manager and back it up securely. Losing or rotating this key without a migration will make enrolled officers' MFA secrets unreadable.

Officer authentication is independent of a government identity provider in this pilot. Passwords are stored as PBKDF2-HMAC-SHA256 hashes. Every officer must enroll an authenticator app before receiving operational permissions: password-only first login creates an enrollment-only session, `POST /api/v1/balochistan/stamp-services/officer-mfa/setup` returns a one-time Base32 secret and `otpauth://` URI, and `POST /api/v1/balochistan/stamp-services/officer-mfa/confirm` enables TOTP after code verification. Subsequent logins require both the password and a six-digit TOTP code (`totp_code`). TOTP secrets are encrypted at rest with Fernet using `BALOCHISTAN_MFA_ENCRYPTION_KEY`; keep this key stable and backed up. Login failures are throttled per source IP: five failed attempts within 15 minutes trigger a 15-minute lockout, with `429` and `Retry-After`. Successful login clears the throttle bucket. Successful login issues a random opaque bearer token whose SHA-256 hash alone is stored server-side. Sessions expire after eight hours and can be revoked on logout or immediately when an account is revoked. The provincial administrator can provision and list accounts and revoke accounts. Roles are `district_officer` (review and audit within the assigned district), `reviewer` (review across districts), `fee_manager` (fee-schedule writes), and `issuer` (document issuance); `provincial_admin` manages accounts and has all pilot permissions. Account provisioning enforces district assignment for district officers. The shared `X-Officer-Key` mechanism has been removed.

This standalone authentication and TOTP control are pilot safeguards, not government identity proofing or a substitute for an approved identity provider. Before production, add password reset and rotation, distributed rate limiting at the API gateway, security event monitoring, TLS-only deployment, managed secret rotation, recovery-code and lost-device procedures, independent penetration testing and a documented officer offboarding process.

Never expose officer session tokens, the bootstrap secret or webhook secret to a browser. Production requires managed secrets, TLS, role-based officer identity, MFA, secure document storage, retention controls, rate limits, CSRF/CORS policy, monitoring, backups, independent security testing, signed treasury integration and independently anchored audit-chain checkpoints.

## Workflow and legal boundary

1. Applicant prepares a draft and creates an application.
2. Applicant submits; system quotes a fee only when a current approved provincial schedule exists.
3. Applicant pays through a future official treasury channel; only a verified treasury receipt can mark the application paid.
4. A provincial officer reviews the request. An approved stamp instrument can be issued only after verified payment.
5. Affidavit/notary users can request an appointment. The notary completes identity checks, witnessing, register entry and seal under the applicable law. The application tracker is not a substitute for those legal acts.

Before production, the Government must identify the competent Board of Revenue / Stamp authority, Treasury, notified stamp schedule and amendments, approved payment channels, authorized stamp vendors/officers, applicable Stamp Act and provincial amendments/rules, Notaries Act/rules, admissible electronic signatures, identity proofing, document retention, dispute/refund/appeal procedures, and the legal effect of electronic instruments. Do not presume a generic e-signature makes an affidavit or notarization valid.

All current records created by the local app are demonstration data. Do not enter CNIC, bank details, signatures, or real affidavits.
