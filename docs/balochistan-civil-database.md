# Balochistan civil registry: X-Road-aligned administration

This experimental service uses the official NIIS X-Road 7 Security Server and Central Server containers in Compose for inter-organisation transport, member/subsystem identity, certificate trust and X-Road service access control. The FastAPI civil-registry service separately manages the local human accounts that operate the registry. These are complementary layers; the local API is not a replacement for X-Road.

## What is modelled from Estonia's X-Road

The implementation follows the documented X-Road separation of concerns:

- **Human administrators:** database-backed users may hold multiple roles. Accounts can be activated/deactivated and role assignments changed.
- **Least privilege:** backend routes authorize against role sets and jurisdiction scope. Unknown permissions are denied.
- **Machine credentials:** role-scoped API keys are stored only as SHA-256 hashes, shown once when created, and can be revoked.
- **Auditability:** account bootstrap, user creation, role changes, activation/deactivation and API-key lifecycle events are written to a security audit table.
- **Organisation/service trust:** X-Road Central Server and Security Server remain responsible for member/subsystem registration, certificate trust and service-level consumer allowlists. A registered member is not automatically granted access to every provider service.

The role names are adapted to this demonstrator. Local civil-registry roles are `PROVINCIAL_ADMIN`, `DISTRICT_ADMIN`, `LOCAL_GOV_ADMIN`, `REGISTRAR`, and `AUDITOR`. X-Road-style administrative roles are `REGISTRATION_OFFICER`, `SYSTEM_ADMINISTRATOR`, `SECURITY_OFFICER`, `SERVICE_ADMINISTRATOR`, and `OBSERVER`. A user can hold multiple roles. District and office scope is enforced in addition to roles.

## Database migrations

Run from `backend`:

```bash
python -m pip install -r requirements.txt
export BALOCHISTAN_CIVIL_DATABASE_URL=sqlite:///./balochistan_civil_synthetic.db
alembic upgrade head
```

Docker Compose runs `alembic upgrade head` before Uvicorn starts. Migration `0002_civil_security` adds user accounts, role assignments, API keys, API-key role assignments and security audit events. Migration `0003_login_throttle` adds persistent login-failure counters and lockout timestamps.

## Bootstrap the first administrator

Accounts are stored in the civil-registry database. `BALOCHISTAN_CIVIL_BOOTSTRAP_USERS` is an optional one-time import mechanism: on startup, each username is inserted only if it does not already exist. It does not overwrite passwords, roles or status for an existing database account. After first bootstrap, manage accounts through the admin API.

Generate a password hash from the `backend` directory:

```bash
python -c 'from app.balochistan_civil_auth import hash_password; print(hash_password("use-a-long-unique-password"))'
```

Set `BALOCHISTAN_CIVIL_BOOTSTRAP_USERS` to a JSON object keyed by username. Each value has `subject`, a `roles` array, `password_salt`, and `password_hash`; scoped users may also have `district_code` or `office_code`. Example structure (replace the placeholder credential fields with generated values):

```json
{
  "civil-system-admin": {
    "subject": "civil-system-admin",
    "roles": ["SYSTEM_ADMINISTRATOR", "PROVINCIAL_ADMIN"],
    "password_salt": "generated-salt-hex",
    "password_hash": "generated-pbkdf2-hash-hex"
  },
  "quetta-registrar": {
    "subject": "quetta-registrar",
    "roles": ["REGISTRAR"],
    "office_code": "LG-DEMO-QTA",
    "password_salt": "generated-salt-hex",
    "password_hash": "generated-pbkdf2-hash-hex"
  }
}
```

Generate a signing secret with `python -c 'import secrets; print(secrets.token_urlsafe(48))'` and set `BALOCHISTAN_CIVIL_AUTH_SECRET` to the output. Keep both bootstrap JSON and signing secret out of source control. Token lifetime defaults to 900 seconds; `BALOCHISTAN_CIVIL_ACCESS_TOKEN_TTL_SECONDS` accepts 60–3600 seconds. Changing the signing secret invalidates existing bearer tokens.

## Human account API

Login: `POST /auth/token` with `{"username":"quetta-registrar","password":"..." }`. The resulting bearer token is short-lived. Failed logins are tracked in the shared database by normalized username (including unknown usernames), so throttling applies across application workers and containers. Defaults are five failures within five minutes followed by a five-minute lockout. Configure `BALOCHISTAN_CIVIL_LOGIN_MAX_FAILURES` (1–20), `BALOCHISTAN_CIVIL_LOGIN_WINDOW_SECONDS` (30–3600), and `BALOCHISTAN_CIVIL_LOGIN_LOCKOUT_SECONDS` (30–86400) to adjust this policy. A successful login clears the counter; lockouts return HTTP 429 with a `Retry-After` header. Every request reloads the account's active status and current role assignments from the database, so deactivation and role changes take effect immediately even while an old token remains unexpired.

Authenticated user and roles: `GET /api/v1/admin/me`.

System Administrator only:
- `GET /api/v1/admin/users`
- `POST /api/v1/admin/users` (create an account; password must be at least 12 characters)
- `PUT /api/v1/admin/users/{user_id}/roles`
- `PATCH /api/v1/admin/users/{user_id}/status`

The system administrator cannot deactivate their own account. Account creation and role changes also validate jurisdiction: district administrators require a district code; local-government administrators, registrars and auditors require an existing office; and an explicitly supplied district must match that office. When an office is supplied without a district, the API derives the office's district automatically.

## Role-scoped API keys

API keys follow the Central Server management pattern: they are associated with roles, the plaintext value is returned only once, only its hash is stored, and revocation is immediate.

- Create: `POST /api/v1/admin/api-keys` (System Administrator)
- List metadata: `GET /api/v1/admin/api-keys` (System Administrator or Security Officer)
- Edit roles: `PUT /api/v1/admin/api-keys/{api_key_id}/roles` (System Administrator or Security Officer; revoked keys cannot be edited)
- Revoke: `DELETE /api/v1/admin/api-keys/{api_key_id}` (System Administrator or Security Officer)
- Review security events: `GET /api/v1/admin/security-audit` (System Administrator or Security Officer)

The key is sent as `Authorization: X-Road-ApiKey token=<key>`. This is an application-local management credential using the documented X-Road header convention; it is not a Central Server API key and does not authenticate a member-to-member X-Road message. The allowed key roles are Registration Officer, System Administrator, Security Officer, Service Administrator and Observer.

## X-Road consumer subsystem enforcement

The X-Road REST service description is served at `GET /xroad/openapi.json`. Every operation declares the mandatory `X-Road-Client` protocol header. Protected registration, record, workflow and history operations additionally require the civil-registry bearer token; the synthetic office directory is read-only and does not require that application token.

Configure exact consumer subsystem identifiers using:

```dotenv
BALOCHISTAN_CIVIL_REQUIRE_XROAD_CLIENT=true
BALOCHISTAN_CIVIL_XROAD_ALLOWED_CLIENTS=TEST/GOV/PK-DEMO-FEDERAL/IDENTITY-PORTAL
```

Multiple approved consumers may be comma-separated. An empty allowlist denies every caller. Requests without the header are denied by default; setting `BALOCHISTAN_CIVIL_REQUIRE_XROAD_CLIENT=false` is reserved for the isolated developer override. The application allowlist supplements, but never replaces, SS5's own service-level and endpoint-level access rights.

Compose connects the civil API only to a dedicated internal backend network shared with SS5. Other X-Road Security Servers cannot directly route to the civil API. The default Compose deployment publishes no host port for the civil API and requires an X-Road client identity. For local-only Swagger/API exploration, explicitly start with `docker compose -f compose.yaml -f compose.dev.yaml up -d --build balochistan-civil-api`; this development override publishes `127.0.0.1:8600` and disables the X-Road-header requirement. Do not use the development override in shared, staging or production environments. A directly exposed API must never trust a caller-supplied `X-Road-Client` header as identity proof: the Security Server must validate the signed X-Road exchange before forwarding the request.

## X-Road responsibilities and deployment

The X-Road Central Server owns the member/subsystem and Security Server registry, trust policy and signed global configuration. Each Security Server uses registered authentication certificates to establish trusted connections. The provider Security Server controls which consumer member/subsystems may invoke the published service. In this repository, SS5 is the intended Balochistan civil-registry provider.

For an actual X-Road deployment, complete the following in the Central Server and SS5 administration interfaces:
1. Register the Balochistan member/subsystem and SS5 identity with the correct instance identifiers.
2. Generate and register SS5's authentication certificate using a CA trusted by the instance.
3. Register the civil-registry service on SS5 and configure its backend URL on the private X-Road network.
4. Grant service access only to the explicitly approved consumer member/subsystems; verify denied consumers are rejected.
5. Keep the FastAPI service unreachable from untrusted networks. The default Compose deployment now publishes no host port and requires X-Road identity; allow inbound traffic only from the provider Security Server network.

The Compose X-Road CA is a development/test CA. Default token PINs and demo identities are not production credentials. Central Server registration, CA issuance, SS5 certificate registration and service ACL configuration are operator tasks; this repository does not claim those have been completed.

## Tests

Run from `backend`:

```bash
python -m pytest test_balochistan_civil_api.py test_balochistan_civil_migrations.py
```

Tests use isolated SQLite databases and synthetic accounts only. This demonstrator is not production identity management: it does not yet provide LDAP/AD integration, MFA, a full certificate lifecycle, hardware security module integration, or high-availability credential cache management. Use an established identity provider and production PKI procedures before real data or public deployment.

## Official references

- [X-Road source repository](https://github.com/nordic-institute/X-Road)
- [Central Server User Guide — users, roles and API keys](https://github.com/nordic-institute/X-Road/blob/develop/doc/Manuals/ug-cs_x-road_6_central_server_user_guide.md)
- [X-Road Security Architecture — authentication and access control](https://docs.x-road.global/Architecture/arc-sec_x_road_security_architecture.html)
- [Security Server User Guide — service and endpoint access rights](https://docs.x-road.global/Manuals/ug-ss_x-road_6_security_server_user_guide.html)


Bootstrap accounts are subject to the same jurisdiction checks as accounts created through the administration API. The application seeds the local-government office directory before processing bootstrap users; office-based roles must reference an existing office, district administrators must specify a district, and a supplied district must match the selected office. When an office is supplied without a district, the district is derived from that office. Invalid bootstrap jurisdiction configuration stops startup rather than creating an incorrectly scoped account.
