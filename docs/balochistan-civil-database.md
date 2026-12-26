# Balochistan civil registry database and authentication

The civil-registration demonstrator owns a separate database and Alembic migration history. Its tables are not created by application startup.

## Apply migrations locally

Run from `backend`:

```bash
python -m pip install -r requirements.txt
export BALOCHISTAN_CIVIL_DATABASE_URL=sqlite:///./balochistan_civil_synthetic.db
alembic upgrade head
uvicorn app.balochistan_civil_main:app --reload --port 8600
```

Docker Compose runs `alembic upgrade head` before Uvicorn starts.

## Configure demo authentication

The protected API uses PBKDF2-HMAC-SHA256 password hashes (310,000 iterations, per-user random salt) and short-lived HMAC-SHA256 bearer tokens. Generate a password record from `backend`:

```bash
python -c 'from app.balochistan_civil_auth import hash_password; print(hash_password("replace-with-a-long-demo-password"))'
```

Set `BALOCHISTAN_CIVIL_DEMO_USERS` to a JSON object keyed by username. Each user entry needs `subject`, `role`, `password_salt`, and `password_hash`; district admins also need `district_code`, while local-government admins, registrars and auditors need `office_code`. Example structure:

```json
{
  "registrar-quetta": {
    "subject": "registrar-quetta",
    "role": "REGISTRAR",
    "office_code": "LG-DEMO-QTA",
    "password_salt": "salt-hex-from-hash_password",
    "password_hash": "digest-hex-from-hash_password"
  }
}
```

Set `BALOCHISTAN_CIVIL_AUTH_SECRET` to a random secret of at least 32 bytes, generated for example with `python -c 'import secrets; print(secrets.token_urlsafe(48))'`. Keep it out of source control. Token lifetime defaults to 900 seconds; `BALOCHISTAN_CIVIL_ACCESS_TOKEN_TTL_SECONDS` accepts 60–3600 seconds. Restart after changing users or the signing secret; changing the secret invalidates existing tokens.

Login using `POST /auth/token` with JSON `{"username":"registrar-quetta","password":"your-demo-password"}`, then send the returned token as `Authorization: Bearer <token>`. Supported roles are `PROVINCIAL_ADMIN`, `DISTRICT_ADMIN`, `LOCAL_GOV_ADMIN`, `REGISTRAR`, and `AUDITOR`.

This is an experimental local mechanism, not a production identity platform. It does not provide MFA, refresh tokens, account lifecycle management, rate limiting, centralized revocation, OIDC integration, or managed key rotation. Before production, replace it with an established identity provider and managed secrets/keys. Do not expose this service publicly or use real citizen data.

## Inspect and change the schema

```bash
alembic current
alembic history
alembic revision --autogenerate -m "describe schema change"
alembic upgrade head
```

Review generated migrations before committing them. Never edit an applied migration; create a new revision. Back up databases before downgrade operations because downgrades can destroy data.

## Tests

Run from `backend`:

```bash
python -m pytest test_balochistan_civil_api.py test_balochistan_civil_migrations.py
```

Tests use temporary SQLite databases and synthetic identities only.
