# National Patient Portal

**Status: synthetic demonstration frontend. Not an official government service and not suitable for real patient information.**

A lightweight, responsive browser portal for the project's synthetic National Health Identity (NHI) and Health Information Exchange (HIE) APIs. It provides:

- Patient identity profile, NPI, masked document metadata, identity/visa status and linked systems.
- Consolidated clinical-record timeline.
- Organization/resource-scoped consent grants with patient-initiated revocation.
- Access history.
- Same-origin API routing, session-only token handling, 15-minute inactivity timeout and explicit disconnect.
- External JavaScript bundle protected by a restrictive script Content Security Policy.

## Run with Docker

Build and run the portal on a Docker network that already contains the Compose services named `health-identity-registry` and `health-exchange-api`:

```bash
docker build -t synthetic-national-patient-portal .
docker run --rm --name patient-portal --network <your-compose-network> -p 8088:8080 synthetic-national-patient-portal
```

Open http://localhost:8088. The fixed same-origin API paths `/identity` and `/exchange` are reverse-proxied by Nginx to the two internal services. The browser does not accept arbitrary API base URLs, preventing patient bearer tokens from being sent to a user-entered third-party host. For a custom deployment, configure the Nginx upstream service names rather than changing API URLs in the browser.

The portal can also be served as a static file from any HTTPS web server. Do not expose the internal API services publicly just to make the browser work; use a same-origin authenticated reverse proxy.

## OIDC sign-in

The portal uses the project-owned OIDC provider through the same-origin /oidc Nginx route. It starts Authorization Code + PKCE S256, stores state/nonce/verifier in sessionStorage for the redirect round-trip, validates the ID-token signature against the provider JWKS and checks issuer, audience, expiry and nonce. Access and rotating refresh tokens remain in JavaScript memory; no tokens are persisted to localStorage or cookies. The refresh token is revoked on sign-out when possible.

The same short-lived access token is sent to both /identity and /exchange. In the OIDC Compose overlay, both APIs independently validate the RS256 signature, issuer, audience and standard time claims, then enforce role and NPI/organization rules. The exchange still enforces patient ownership and active consent; OIDC login does not grant clinical-record access.

Start the OIDC overlay and configure an administrator-provisioned synthetic account in your untracked .env. See apps/federal/oidc-provider/README.md and the root README for the exact local setup. The account needs PATIENT role and an NPI claim that has an approved exchange identity crosswalk.

## API contract used

Identity service (default proxy prefix `/identity`):
- `GET /api/v1/me`

Health exchange service (default proxy prefix `/exchange`):
- `GET /api/v1/patients/{npi}/records`
- `GET /api/v1/patients/{npi}/consents`
- `POST /api/v1/patients/{npi}/consents/{consent_id}/revoke`
- `GET /api/v1/patients/{npi}/access-history`

The portal uses the NPI returned by the authenticated identity profile for every exchange request; it does not let the user type another patient's key. The backend remains authoritative for token-to-patient ownership checks. Revocation requires an explicit confirmation and is sent only to the patient's own NPI route.

## Security and production gaps

This is a UI client, not an authentication system. Demo tokens are static operator configuration, not verified identity proofing, OAuth/OIDC, MFA or phishing-resistant credentials. Production deployment requires a secure identity-provider flow, short-lived scoped tokens, CSRF protections if cookie sessions are introduced, strict CSP, TLS, rate limits, accessibility/usability testing, privacy impact assessment, legal authority, independent penetration testing, and clinical safety review. Do not put real patient data or real identity documents into this sandbox.

The portal displays only fields returned by the APIs; it does not request or store raw CNIC, passport, visa reference or other document numbers. Clinical data is rendered as escaped text and JSON, not interpreted as HTML.
