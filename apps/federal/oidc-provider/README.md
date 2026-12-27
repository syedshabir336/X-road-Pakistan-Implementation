# Pakistan X-Road OIDC Provider

First-party OpenID Connect provider for the synthetic Pakistan X-Road prototype. It is a project-owned service, not Keycloak, Auth0, Entra ID or an official government identity system.

## Implemented protocol surface

- OIDC discovery and RSA JWKS publication.
- Authorization Code flow with mandatory PKCE S256.
- One public browser client (sehat-portal) with exact redirect-URI allowlisting.
- Short-lived RS256 access and ID tokens; access tokens target pakistan-xroad-apis. Provider-side access-session records, authenticated token introspection and revocation are available for confidential resource-server integrations.
- Rotating one-use refresh tokens, one-time login tickets and single-use authorization codes.
- Scrypt password hashing, disabled-account checks and basic login audit events.
- Administrator-provisioned accounts only. Bootstrap is insert-only.
- Signing key persists in a private data volume; the offline admin CLI can rotate it while publishing overlapping public verification keys.

## Local deployment

Use the Compose overlay:

    cp .env.example .env
    # Set OIDC_BOOTSTRAP_USERS in .env; example below is synthetic/local-only.
    docker compose -f compose.yaml -f compose.oidc.yaml up --build -d oidc-provider national-patient-portal

Example .env entry (replace the password; never commit .env):

    OIDC_BOOTSTRAP_USERS=[{"username":"demo.patient","password":"REPLACE-WITH-A-LONG-UNIQUE-PASSWORD","display_name":"Demo Patient","roles":["PATIENT"],"claims":{"npi":"npi-demo-patient1"}}]
    OIDC_ISSUER=http://localhost:8088/oidc
    OIDC_CLIENT_ID=sehat-portal
    OIDC_API_AUDIENCE=pakistan-xroad-apis

Open http://localhost:8088. The provider is reverse-proxied under /oidc; do not expose its container port directly. The issuer must match the browser-visible issuer exactly.

## Current integration status

The patient portal now uses this provider with Authorization Code + PKCE. When the OIDC Compose overlay is enabled, the National Health Identity patient/registrar routes and Health Information Exchange patient/clinician/pharmacy routes independently validate the access-token signature through the provider JWKS, issuer, audience and time claims, then enforce their own role and domain checks. The exchange preserves patient ownership and active-consent enforcement.

The OIDC overlay also enables NADRA citizen/centre-staff routes, the federal identity-verification consumer, the federal Business Registry, the education registry, and Balochistan Civil Registry human-user authorization. Business-registry tokens need authority, province and role claims; education tokens need an explicit education_role and relevant institution/student claims; civil-registry tokens must map to an active local civil-user account and still pass the X-Road consumer-identity check. Public read-only provincial directories and X-Road-protected service-to-service adapters retain their current trust controls; client-credentials support exists for confidential workloads, but a complete per-service authorization and migration programme remains unfinished. A successful login does not itself authorize access to any service or dataset.

## Security boundary

**Production startup is deliberately blocked.** Setting `OIDC_ENVIRONMENT=production` (or `prod`) makes the provider fail startup because it currently uses SQLite and filesystem-managed signing keys and has no independently approved production deployment architecture. This is a safety guard, not a production mode. The service remains a synthetic-only prototype and is not independently OIDC-conformance-tested or penetration-tested. Privileged-account TOTP MFA is now enforced by the OIDC login flow when enabled/configured; self-service password reset and self-service registration, federation, consent screen, dynamic client registration, automated scheduled key rotation, and high-availability deployment are not implemented. Manual signing-key rotation is supported; it requires an operator-controlled restart and overlap window. Use HTTPS in shared environments and establish backups and a tested key-rotation procedure before broader use. Never use real citizen/patient data or credentials.

## Machine-to-machine clients

OAuth 2.0 client_credentials is supported for confidential X-Road service identities. Provision clients with OIDC_CONFIDENTIAL_CLIENTS in the untracked environment file. Each client needs a unique client_id, a high-entropy client_secret of at least 32 characters, roles, and narrowly scoped claims. Secrets are stored as scrypt hashes in the OIDC database and are never returned by the provider.

A service requests a short-lived access token from the same-origin token endpoint (or the internal provider endpoint) using HTTP Basic client authentication and scope xroad.service. The returned token has the shared API audience, client_id, service:<client_id> subject, roles and service claims; it does not include an ID token or refresh token. Rotate secrets through a controlled credential migration; bootstrap is insert-only. The HIE provider route accepts a PROVIDER role plus provider_id from such a token when OIDC_REQUIRED is enabled.

Example client entry (replace with a randomly generated secret):

    OIDC_CONFIDENTIAL_CLIENTS=[{"client_id":"hie-provider-demo","client_secret":"REPLACE-WITH-32-PLUS-RANDOM-CHARACTERS","roles":["PROVIDER"],"claims":{"provider_id":"demo-provider-1"}}]


## Administrator provisioning

For ongoing account management, prefer the offline CLI over editing bootstrap environment values. Bootstrap is insert-only and is intended for first-start fixtures.

Create a patient account (interactive password prompt):

    docker compose -f compose.yaml -f compose.oidc.yaml exec oidc-provider python -m app.admin create-user --username demo.patient --display-name "Demo Patient" --roles PATIENT --claims '{"npi":"npi-demo-patient1"}'

Create a registrar or staff account by changing the roles and signed claims. Disable an account or confidential client with:

    docker compose -f compose.yaml -f compose.oidc.yaml exec oidc-provider python -m app.admin disable-user --username demo.patient
    docker compose -f compose.yaml -f compose.oidc.yaml exec oidc-provider python -m app.admin disable-client --client-id hie-provider-demo

Revoke every active access session, refresh credential, unused authorization code and pending MFA challenge after a suspected compromise or verified recovery event:

    docker compose -f compose.yaml -f compose.oidc.yaml exec oidc-provider python -m app.admin revoke-sessions --username demo.patient

Reset an account password after verifying the account holder through an independent help-desk process:

    docker compose -f compose.yaml -f compose.oidc.yaml exec oidc-provider python -m app.admin reset-password --username demo.patient

The command requires a 14-character minimum password and confirmation. It invalidates stored refresh credentials, active access-session records, unused authorization codes and pending MFA challenges. APIs that do not enforce provider introspection still accept an otherwise-valid self-contained access token until expiry; revocation guarantees therefore depend on each resource server's configured enforcement.

Provision a machine client with create-client; the CLI generates a random secret and displays it once. Store it in a secret manager and pass it only to the calling service. Never put generated secrets in Git, command history, logs, or issue trackers. CLI operations are local to the container and add audit events.



## Access-session introspection and revocation

Every access token issued through authorization_code, refresh_token, or client_credentials now has a corresponding provider-side access_sessions record keyed by its JWT ID (jti). The provider exposes OAuth-style endpoints in discovery:

- POST /introspect: requires HTTP Basic authentication by an active confidential client. Submit token as form data. The response reports active=false for invalid, expired, unknown, revoked, disabled-user or disabled-client tokens. Active responses include subject, client, scope, roles and standard timestamps. Responses are no-store.
- POST /revoke: requires HTTP Basic authentication by an active confidential client. Submit token as form data. It revokes that client's refresh token or access-token session. Unknown tokens receive an empty success response to avoid token-state disclosure.

Disabling a user, resetting their password, or using revoke-sessions revokes all stored access sessions and refresh credentials for that subject. Disabling a confidential client revokes its access sessions and refresh credentials. The provider checks account/client active state during introspection as a second guard.

**Department adapters:** optional per-request introspection is now implemented in the business registry, education registry, health identity registry, health information exchange, Balochistan civil-registration API, federal interoperability consumer, and NADRA citizen/centre identity endpoints. Each adapter first verifies the JWT signature, issuer, audience and expiry, then (when enabled) calls the provider's introspection endpoint. The adapter accepts the token only when the response is explicitly active=true. Network errors, invalid credentials, malformed responses and timeouts fail closed. Calls use a two-second timeout and are not cached, so the prototype trades availability and latency for prompt revocation.

The OIDC Compose overlay now requires introspection by default (`OIDC_INTROSPECTION_REQUIRED=true`). Before starting the overlay, provision a distinct confidential OAuth client for each API in OIDC_CONFIDENTIAL_CLIENTS and place each client ID/secret in its matching untracked .env variables. Missing credentials or an unavailable provider cause protected API requests to fail closed: HEALTH_IDENTITY_REGISTRY_INTROSPECTION_CLIENT_ID/SECRET, HEALTH_EXCHANGE_API_INTROSPECTION_CLIENT_ID/SECRET, BUSINESS_REGISTRY_API_INTROSPECTION_CLIENT_ID/SECRET, EDUCATION_REGISTRY_API_INTROSPECTION_CLIENT_ID/SECRET, BALOCHISTAN_CIVIL_API_INTROSPECTION_CLIENT_ID/SECRET, INTEROPERABILITY_CONSUMER_INTROSPECTION_CLIENT_ID/SECRET, and NADRA_API_INTROSPECTION_CLIENT_ID/SECRET. Keep OIDC_INTROSPECTION_REQUIRED=true; setting it false disables immediate revocation and is not suitable for shared environments. Never reuse an end-user token or embed a client secret in browser code. Keep the switch false until every corresponding client is registered and the secret values are configured.

Other resource servers in this repository have not yet been migrated to introspection and continue to rely on the ten-minute access-token expiry. A department API that only validates the JWT signature, issuer, audience and expiry will continue accepting a previously issued token until expiry. The integration does not cover every provincial or federal API yet; those adapters must be migrated and tested before claiming system-wide immediate revocation.

For an introspection smoke test, provision a dedicated confidential resource-server client and call:

    curl -u resource-server-demo:REPLACE_WITH_SECRET -d token="$ACCESS_TOKEN" http://oidc-provider:8000/introspect

Revoke a token using the same authenticated channel:

    curl -u resource-server-demo:REPLACE_WITH_SECRET -d token="$ACCESS_TOKEN" -X POST http://oidc-provider:8000/revoke

The current implementation is a single-provider SQLite prototype. Multi-instance deployments require a shared transactional session store, high availability, operational monitoring and key management; this is not a production deployment design.

## Privileged-account MFA

TOTP MFA is enforced inside the OIDC authorization login flow, not by portal JavaScript. The default required-role set is configurable with OIDC_MFA_REQUIRED_ROLES and includes administrator, registrar, supervisor, auditor, identity-verifier and credential-administrator roles. Accounts in that set cannot sign in until an authorized offline operator enrolls and confirms MFA. Any other account with MFA enabled must also complete the second factor.

Before enrollment, configure OIDC_MFA_ENCRYPTION_KEY in the untracked .env file. Generate a random 32-byte key with:

    python -c 'import secrets,base64; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("="))'

Store this value in a durable secret manager and keep it unchanged across restarts and backups. It encrypts TOTP seeds with AES-256-GCM. Losing it prevents decryption of enrolled seeds and requires controlled MFA reset/re-enrollment. Never commit this value.

Start enrollment for an existing active account:

    docker compose -f compose.yaml -f compose.oidc.yaml exec oidc-provider python -m app.admin mfa-enroll --username demo.admin

Provision the displayed otpauth:// URI in the user's authenticator application (or enter the displayed secret manually). Confirm possession:

    docker compose -f compose.yaml -f compose.oidc.yaml exec oidc-provider python -m app.admin mfa-confirm --username demo.admin

The command prompts for the current six-digit TOTP. On success, it enables MFA and displays ten one-time 128-bit recovery codes. Deliver these through a secure out-of-band channel and have the operator store them securely; they are not retrievable later. Each recovery code is accepted once and consumed transactionally. TOTP time steps are also tracked to reject replay. MFA challenges expire after three minutes and allow at most five failed attempts.

Emergency disable/re-enrollment is an offline administrator operation and must follow identity proofing and an audited help-desk procedure:

    docker compose -f compose.yaml -f compose.oidc.yaml exec oidc-provider python -m app.admin mfa-disable --username demo.admin

Disabling MFA removes the enrolled seed and recovery codes and revokes that user's access sessions, refresh tokens and unused authorization codes. A privileged account remains blocked from login until it is enrolled and confirmed again. This command does not replace identity verification or dual-control procedures for real systems.

MFA does not by itself provide phishing resistance; TOTP can be phished. Production deployments should evaluate WebAuthn/FIDO2, hardware-backed credentials, rate limiting at the edge, secure recovery workflows, key backup/rotation, and independent security review. No production assurance is implied.

## Department claim contract

Provision only the claims required by the account's role. The APIs make authorization decisions independently; the following claims are identifiers and jurisdiction context, not blanket permissions.

| Department role | Required signed claims |
|---|---|
| Patient | PATIENT role, npi |
| Clinician | CLINICIAN role, actor_id, organization_id |
| Pharmacy | PHARMACY role, pharmacy_id (or organization_id) |
| Business registrar | REGISTRAR/SUPERVISOR/AUDITOR role, authority, province for provincial registrars, registrar_id |
| Business credential administrator | CREDENTIAL_ADMIN role, operator_id |
| Education staff/student | education_role included in roles; institution_id for institution staff; student_ref for STUDENT |
| Balochistan civil registry | civil_subject matching the pre-provisioned CivilUser.subject; the local account's roles and office/district scope remain authoritative |
| NADRA centre staff | CENTRE_SUPERVISOR or NADRA_ADMIN role, staff_id, centre_id |
| Federal identity verification | IDENTITY_VERIFIER or NADRA_ADMIN role |
| NADRA citizen | CITIZEN role, citizen_id matching an active synthetic citizen identity |

Do not put CNICs, real patient identifiers, passwords, or unnecessary personal data in claims. Use synthetic identifiers only. Keep identity crosswalks in their authoritative registries rather than copying them into tokens.

## Signing-key rotation runbook

The provider supports overlapping RS256 public keys so access tokens issued immediately before a rotation remain verifiable while verifiers refresh their JWKS cache. Rotation is an operator action, not an automatic schedule.

1. Back up the OIDC database and /data/signing-key.pem securely. Restrict access to the backup.
2. Stop the provider so no tokens are minted during the key-file transition:

       docker compose -f compose.yaml -f compose.oidc.yaml stop oidc-provider

3. Run the offline rotation command against the persistent OIDC volume:

       docker compose -f compose.yaml -f compose.oidc.yaml run --rm --no-deps oidc-provider python -m app.admin rotate-signing-key

4. Copy the printed archived public key path into .env as OIDC_PREVIOUS_SIGNING_KEYS=/data/keys/<old-kid>.pub.pem. If older overlap keys are still within their retirement window, retain their comma-separated paths too. The archive contains public material only; the active private key remains at /data/signing-key.pem.
5. Start the provider and its API consumers. Check /.well-known/jwks.json publishes both the new and previous kid values. Confirm consumers can validate a test token signed before rotation and a token signed after rotation.
6. Keep the previous public key published for at least the maximum access/ID-token lifetime plus the longest verifier JWKS cache lifetime and deployment propagation margin. Only then remove that path from OIDC_PREVIOUS_SIGNING_KEYS, restart, and securely retain or dispose of the public archive according to the audit/retention policy.

Never delete or replace the active private key manually. Never put private-key backups in Git or ordinary logs. If the active private key is lost or suspected compromised, treat this as an incident: rotate immediately, assess token/session exposure, and revoke affected sessions/credentials rather than relying on the normal overlap window.
