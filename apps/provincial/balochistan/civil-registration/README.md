# Balochistan synthetic civil-registration demonstrator

This is a standalone, synthetic-only birth, death, and marriage workflow demonstrator. It is not an official government service and does not issue legally valid certificates. Never enter real citizen or civil-registration data.

## Run and test

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
export BALOCHISTAN_CIVIL_AUTH_SECRET='replace-with-at-least-32-random-bytes-for-local-testing'
alembic upgrade head
uvicorn app.balochistan_civil_main:app --reload
python -m pytest -q
```

## Isolated configuration

- `BALOCHISTAN_CIVIL_DATABASE_URL`: dedicated database URL (default local SQLite file).
- `BALOCHISTAN_CIVIL_AUTH_SECRET`: required, at least 32 bytes; use a secret manager outside local tests.
- `BALOCHISTAN_CIVIL_BOOTSTRAP_USERS`: optional JSON object of initial demo users with pre-hashed credentials.
- `BALOCHISTAN_CIVIL_REQUIRE_XROAD_CLIENT` and `BALOCHISTAN_CIVIL_XROAD_ALLOWED_CLIENTS`: caller allow-list policy.

Build with `docker build -t balochistan-civil:local .`. The image contains the independent Alembic history; startup runs `alembic upgrade head` before Uvicorn. The service must retain its own database, credentials, audit trail, security policy, image, and deployment lifecycle, separate from the provincial directory provider.

This demonstrator requires independent security, privacy, legal, operational, and data-governance review before any non-synthetic use. It must not be used to register real births, deaths, or marriages.


## Local and domicile certificate workflow (synthetic demonstrator)

The service provides separate **LOCAL** and **DOMICILE** request categories for administrative tracking. It does not assume that the categories have identical legal tests or that one is accepted wherever the other is required; the Government must confirm their statutory meaning and when each is appropriate. The workflow supports citizen submission, district-scoped review, field verification, approval, certificate issuance, revocation, an audit history and QR/token verification. The verifier, approver and issuer must be different officers. The public verification endpoint reveals certificate metadata only and never returns applicant identity or CNIC.

The workflow does not automate legal eligibility decisions. The competent Deputy Commissioner / district authority must apply the current notified rules and record reasons. Government materials describe certificates as issued by the respective Deputy Commissioner and some administrative procedures require verification by the concerned district. Confirm current forms, evidence, appeals, fees, validity and authority before production.

Routes are under /api/v1/balochistan/domicile. Full CNIC values and document contents are not stored in this service. Only the last four CNIC digits and opaque secure-vault document references are accepted. Identity verification references must be issued by an approved NADRA integration before production; this demo does not validate them. The application remains synthetic and does not issue legally valid certificates.


## HEC scholarship verification consumer

The protected operation `POST /api/v1/balochistan/domicile/xroad/verify` is intended for the HEC scholarship eligibility service over X-Road. Add the HEC consumer subsystem identifier to `BALOCHISTAN_CIVIL_XROAD_ALLOWED_CLIENTS` on this provider. The operation requires an allowed `X-Road-Client` identity and matches the certificate number and certificate type to an issued record and checks that the authenticated student identity subject reference matches the identity-verification reference stored when the certificate application was submitted. It returns only `verified`, status, certificate type, province and district code; it does not return applicant name, CNIC data or document references. The certificate number is used only for the live lookup and is not stored by HEC. The identity subject reference must be a common trusted pseudonymous identifier issued through the approved identity-proofing process; the current demo does not establish that cross-domain trust. The `consent_reference` is supplied by the HEC application workflow and should be retained in HEC audit records.

The X-Road client header is only trustworthy when the service is reachable through the authenticated Security Server ingress and cannot be called directly from an untrusted network. The header allow-list alone is not a substitute for Security Server mTLS, service ACLs or network isolation.
