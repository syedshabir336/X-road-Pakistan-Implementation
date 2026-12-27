# Pakistan X-Road OIDC Provider

First-party OpenID Connect provider for the synthetic Pakistan X-Road prototype. It is a project-owned service, not Keycloak, Auth0, Entra ID or an official government identity system.

## Implemented protocol surface

- OIDC discovery and RSA JWKS publication.
- Authorization Code flow with mandatory PKCE S256.
- One public browser client (sehat-portal) with exact redirect-URI allowlisting.
- Short-lived RS256 access and ID tokens; access tokens target pakistan-xroad-apis.
- Rotating one-use refresh tokens, one-time login tickets and single-use authorization codes.
- Scrypt password hashing, disabled-account checks and basic login audit events.
- Administrator-provisioned accounts only. Bootstrap is insert-only.
- Signing key persists in a private data volume.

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

## Integration status

This is the provider foundation slice. Existing NHI and HIE API authorization still needs migration from their static token maps to strict issuer/audience/signature/scope validation before the portal can use OIDC end-to-end. Until that API migration is complete, this provider is not a replacement for all prototype authentication. A successful login does not itself authorize patient-record access.

## Security boundary

Synthetic-only prototype. Not independently OIDC-conformance-tested or penetration-tested. No MFA, self-service registration, password reset, account recovery, federation, consent screen, client registration, asymmetric key rotation, or high-availability deployment is implemented. Use HTTPS in shared environments and establish backups and a tested key-rotation procedure before broader use. Never use real citizen/patient data or credentials.
